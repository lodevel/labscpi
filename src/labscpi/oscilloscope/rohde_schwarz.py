"""Rohde & Schwarz oscilloscope adapter — moved VERBATIM from
labscpi.oscilloscope_scpi. RohdeSchwarzScope is the brand's ONE general
adapter (no MODEL_PATTERNS): it wins stage 1 of pick_adapter on the IDN
vendor field; there are no R&S model adapters yet. Its commands follow the R&S RTB 2 User
Manual 1333.1611.02 v15 (RTM3000 and RTA4000 share them); untested on hardware.
"""
from __future__ import annotations

import re

from .base import SOURCE_RE, BaseAdapter, BrandAdapter, MathOperator, Measure, TriggerSlope, TriggerSweepMode

class RohdeSchwarzScope(BrandAdapter):
    brand = "Rohde&Schwarz"
    vendor_aliases = ("R&S", "R\u0026S", "ROHDE")

    TOKEN_MAP = BaseAdapter.TOKEN_MAP | {
        # R&S RTx/RTB hardware exposes bare :MEAS:DEL / :MEAS:PHASe and
        # has no edge-locked items. The grammar still requires the
        # operator to author with an explicit edge (RR_/RF_/FR_/FF_);
        # at the wire level we collapse all 8 onto the bare commands
        # so the scope's last-configured edges (set earlier in the
        # procedure) carry the operator's edge intent. Vendors adding
        # native edge-locked commands later can override this.
        # MEASurement<m>:MAIN types (RTB 2 UM 1333.1611.02 v15, p.387-389).
        "measure": BaseAdapter.TOKEN_MAP["measure"] | {
            "VPP": "PEAK", "VMAX": "UPEakvalue", "VMIN": "LPEakvalue", "TOP": "HIGH", "BASE": "LOW",
            "AVG": "MEAN", "RMS": "RMS", "FREQ": "FREQuency", "PERIOD": "PERiod",
            "RISE": "RTIMe", "FALL": "FTIMe", "PDUTY": "PDCYcle", "NDUTY": "NDCYcle",
            "PWID": "PPWidth", "NWID": "NPWidth",
            "RR_DELAY": "DEL", "RF_DELAY": "DEL",
            "FR_DELAY": "DEL", "FF_DELAY": "DEL",
            "RR_PHASE": "PHASe", "RF_PHASE": "PHASe",
            "FR_PHASE": "PHASe", "FF_PHASE": "PHASe",
        },
        "slope": BaseAdapter.TOKEN_MAP["slope"] | {"BOTH": "EITHer"},  # TRIGger:A:EDGE:SLOPe p.334
    }

    # Math channel n is CALCulate:MATH<n> (RTB 2 User Manual 1333.1611.02 v15 §16.6.2; RTM3000, RTA4000
    # the same): :SCALe in V/div (p.352), :STATe (p.350). As a source (MEASurement<m>:SOURce, p.389) a
    # channel is CH<n> and a math channel MA<n>.
    MATH_TOKEN = "CALCulate:MATH"
    # The expression's operation (CALCulate:MATH<m>[:EXPRession][:DEFine], p.351).
    _EXPRESSION = {"ADD": "ADD", "SUBTRACT": "SUB", "MULTIPLY": "MUL", "DIVIDE": "DIV"}

    def set_math_function(self, math: int, op: MathOperator | str, src_a: str, src_b: str) -> None:
        # CALCulate:MATH<m>[:EXPRession][:DEFine] "SUB(CH1,CH2)" (p.350-351)
        key = op.value if hasattr(op, "value") else str(op).upper()
        expr = f"{self._EXPRESSION.get(key, key)}({self.source_token(src_a)},{self.source_token(src_b)})"
        self.s.write(f'{self._math_ns(math)}:EXPR:DEF "{expr}"')

    # A math channel's offset is its vertical position, in divisions (CALCulate:MATH<m>:POSition, p.352):
    # volts = divisions x its scale (CALCulate:MATH<m>:SCALe, V/div).
    def set_channel_offset(self, ch: int, volts: float, *, math: bool = False) -> None:
        if not math:
            return super().set_channel_offset(ch, volts)
        self.s.write(f"{self._math_ns(ch)}:POS {volts / self.get_channel_scale(ch, math=True)}")

    def get_channel_offset(self, ch: int, *, math: bool = False) -> float:
        if not math:
            return super().get_channel_offset(ch)
        return float(self.s.query(f"{self._math_ns(ch)}:POS?")) * self.get_channel_scale(ch, math=True)

    def source_token(self, src: str) -> str:
        m = SOURCE_RE.fullmatch(src)
        return f"{'CH' if m.group(1) == 'CHAN' else 'MA'}{m.group(2)}" if m else src

    # --- Trigger: the A trigger (§16.5, p.332-334) ---
    def set_trigger(self, *, edge_src: str, level: float | None = None, slope: TriggerSlope | str | None = None) -> None:
        src = self.source_token(edge_src)
        self.s.write(":TRIGger:A:TYPE EDGE")                                   # TRIGger:A:TYPE p.333
        self.s.write(f":TRIGger:A:SOURce {src}")                               # TRIGger:A:SOURce p.332
        if level is not None:
            # TRIGger:A:LEVel<n>[:VALue] p.334: n is the analog channel, 5 the external input.
            m = re.fullmatch(r"CH([1-9][0-9]*)", src)
            n = m.group(1) if m else ("5" if src.upper().startswith("EXT") else "")
            self.s.write(f":TRIGger:A:LEVel{n} {level}")
        if slope is not None:
            self.s.write(f":TRIGger:A:EDGE:SLOPe {self._tok('slope', slope)}")  # TRIGger:A:EDGE:SLOPe p.334

    def set_trigger_sweep(self, mode: TriggerSweepMode | str) -> None:
        token = self._tok('trig_sweep', mode)
        if token == "SINGLE":
            self.s.write(":SINGle")                                             # SINGle p.314
        else:
            self.s.write(f":TRIGger:A:MODE {token}")                           # TRIGger:A:MODE AUTO|NORMal p.332

    def get_trigger_sweep(self) -> TriggerSweepMode | str:
        return self._untok('trig_sweep', self.s.query(":TRIGger:A:MODE?").strip())

    # --- Measurements: place 1 (MEASurement<m>, §16.7.2, p.386-394) ---
    _MEAS = ":MEASurement1"

    def _meas_setup(self, kind: Measure | str, src: str, src2: str | None) -> None:
        t = self._meas_token(kind)
        self.s.write(f"{self._MEAS}:MAIN {t}")                                  # MEASurement<m>:MAIN p.387
        sources = self.source_token(src) + ("" if src2 is None else f",{self.source_token(src2)}")
        self.s.write(f"{self._MEAS}:SOURce {sources}")                          # MEASurement<m>:SOURce p.389
        k = kind.value if hasattr(kind, "value") else str(kind).upper()
        if k.endswith("_DELAY"):                                                # MEASurement<m>:DELay:SLOPe p.389
            edge = {"R": "POSitive", "F": "NEGative"}
            self.s.write(f"{self._MEAS}:DELay:SLOPe {edge[k[0]]},{edge[k[1]]}")
        self.s.write(f"{self._MEAS}:ENABle ON")                                 # MEASurement<m>[:ENABle] p.386

    def enable_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None):
        self._meas_setup(kind, src, src2)

    def get_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None) -> float:
        self._meas_setup(kind, src, src2)
        return self._parse_float(self.s.query(f"{self._MEAS}:RESult?"))         # MEASurement<m>:RESult[:ACTual]? p.391

    def enable_measure_stats(self, on: bool = True) -> None:
        self.s.write(f"{self._MEAS}:STATistics {self._bstr(on)}")               # MEASurement<m>:STATistics[:ENABle] p.390

    def clear_measure_stats(self) -> None:
        self.s.write(f"{self._MEAS}:STATistics:RESet")                          # MEASurement<m>:STATistics:RESet p.390

    def measure_stats(self, kind: Measure | str, src: str = "CHAN1") -> dict:
        # MEASurement<m>:RESult:AVG? / :NPEak? / :PPEak? / :STDDev? p.392-393
        self._meas_setup(kind, src, None)
        q = {"MEAN": "AVG", "MIN": "NPEak", "MAX": "PPEak", "STD": "STDDev"}
        return {stat: self._parse_float(self.s.query(f"{self._MEAS}:RESult:{word}?")) for stat, word in q.items()}

    # A channel or math channel is shown with :STATe (CHANnel<m>:STATe, CALCulate:MATH<m>:STATe).
    def set_channel_enabled(self, ch: int, on: bool, *, math: bool = False) -> None:
        self.s.write(f":{self._chan(ch, math)}:STAT {self._bstr(on)}")

    def is_channel_enabled(self, ch: int, *, math: bool = False) -> bool | None:
        return self._parse_bool(self.s.query(f":{self._chan(ch, math)}:STAT?"))

    def screenshot_png(self) -> bytes:
        self.s.write(":HCOP:DEV:LANG PNG")
        self.s.write(":HCOP:IMM")
        return self.resource_read_raw()
