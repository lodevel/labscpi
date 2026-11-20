"""Rohde & Schwarz oscilloscope adapter. RohdeSchwarzScope is the brand's ONE
general adapter (no MODEL_PATTERNS): it wins stage 1 of pick_adapter on the IDN
vendor field; there are no R&S model adapters yet. Written from the R&S RTB 2
User Manual, untested on hardware.
"""
from __future__ import annotations

from .base import BaseAdapter, BrandAdapter, Measure, TriggerSweepMode

class RohdeSchwarzScope(BrandAdapter):
    brand = "Rohde&Schwarz"
    vendor_aliases = ("R&S", "R\u0026S", "ROHDE")

    # Commands of the RTB 2000 / RTM3000 / RTA4000 (R&S RTB 2 User Manual, remote commands).
    TOKEN_MAP = BaseAdapter.TOKEN_MAP | {
        # MEASurement:MAIN types. A delay's edges go by MEASurement:DELay:SLOPe
        # ("delay_edge"); a phase has none, so the four phase kinds are one.
        "measure": BaseAdapter.TOKEN_MAP["measure"] | {
            "VPP": "PEAK", "VMAX": "UPEakvalue", "VMIN": "LPEakvalue", "TOP": "HIGH", "BASE": "LOW",
            "AVG": "MEAN", "FREQ": "FREQuency", "PERIOD": "PERiod", "RISE": "RTIMe", "FALL": "FTIMe",
            "PDUTY": "PDCYcle", "NDUTY": "NDCYcle", "PWID": "PPWidth", "NWID": "NPWidth",
            "RR_DELAY": "DEL", "RF_DELAY": "DEL",
            "FR_DELAY": "DEL", "FF_DELAY": "DEL",
            "RR_PHASE": "PHASe", "RF_PHASE": "PHASe",
            "FR_PHASE": "PHASe", "FF_PHASE": "PHASe",
        },
        "slope": BaseAdapter.TOKEN_MAP["slope"] | {"BOTH": "EITHer"},
        "delay_edge": {"R": "POSitive", "F": "NEGative"},
        "meas_stat": {"MEAN": "AVG", "MIN": "NPEak", "MAX": "PPEak", "STD": "STDDev"},
        # Math is an expression, SUB(CH1,CH2); a source is CH<n> / MA<n>; EXTernanalog is level input 5.
        "math": BaseAdapter.TOKEN_MAP["math"] | {"SUBTRACT": "SUB", "MULTIPLY": "MUL", "DIVIDE": "DIV"},
        "source": {"CHAN": "CH", "MATH": "MA"},
        "trig_input": {"EXT": "5"},
        "channel_cmd": BaseAdapter.TOKEN_MAP["channel_cmd"] | {
            "SHOW": ":{chan}:STATe ON", "HIDE": ":{chan}:STATe OFF", "SHOWN": ":{chan}:STATe?",
        },
        "math_cmd": BaseAdapter.TOKEN_MAP["math_cmd"] | {
            "OFFSET": "{ns}:POSition",
            "SHOW": "{ns}:STATe ON", "HIDE": "{ns}:STATe OFF", "SHOWN": "{ns}:STATe?",
            "DEFINE": '{ns}:EXPRession:DEFine "{op}({a},{b})"',
        },
    }

    # Math channel n is CALCulate:MATH<n>; its offset is its position, in divisions of its scale.
    # The sign (owner to confirm): +1 moves the trace up; -1 would follow the analog offset.
    MATH_TOKEN = "CALCulate:MATH"
    MATH_OFFSET_IN_DIVISIONS = True
    MATH_OFFSET_SIGN = 1

    # Trigger: the A trigger; its level is per input (TRIGger:A:LEVel<n>). A single acquisition
    # is done when ACQuire:STATe? reads COMPlete; *TRG forces a trigger.
    TRIG_STATUS_QUERY = ":ACQuire:STATe?"
    TRIG_DONE = ("COMP",)
    TRIG_FORCE_CMD = "*TRG"
    TRIG_TYPE_CMD = ":TRIGger:A:TYPE EDGE"
    TRIG_SOURCE_CMD = ":TRIGger:A:SOURce"
    TRIG_LEVEL_CMD = ":TRIGger:A:LEVel{input}"
    TRIG_SLOPE_CMD = ":TRIGger:A:EDGE:SLOPe"
    TRIG_SWEEP_CMD = ":TRIGger:A:MODE"

    def set_trigger_sweep(self, mode: TriggerSweepMode | str) -> None:
        # The trigger mode is AUTO or NORMal; a single acquisition is the SINGle command, which
        # completes only on a trigger: no *OPC? wait.
        if self._tok('trig_sweep', mode) == "SINGLE":
            with self.s.suspend_opc():
                self.s.write(":SINGle")
            return
        super().set_trigger_sweep(mode)

    # Measurements: one measurement place (MEASurement<m>, 1..8) per measurement, set up once
    # (the places are taken in turn); its results wait for a valid acquisition (TIMeout:AUTO).
    MEAS_PLACE = ":MEASurement{n}"
    MEAS_PLACES = 8

    def __init__(self, s, idn: str):
        super().__init__(s, idn)
        self._meas_places: dict[tuple, str] = {}    # (type, source, source 2) -> its place
        self._meas_count = 0

    def _meas_place(self, kind: Measure | str, src: str, src2: str | None) -> str:
        key = (self._meas_token(kind), self.source_token(src), src2 and self.source_token(src2))
        if key not in self._meas_places:
            place = self.MEAS_PLACE.format(n=self._meas_count % self.MEAS_PLACES + 1)
            self._meas_count += 1
            self._meas_places = {k: p for k, p in self._meas_places.items() if p != place}
            self._meas_places[key] = place
            t, s1, s2 = key
            self.s.write(f"{place}:MAIN {t}")
            self.s.write(f"{place}:SOURce {s1}" + (f",{s2}" if s2 else ""))
            k = self._key(kind)
            if k.endswith("_DELAY"):
                self.s.write(f"{place}:DELay:SLOPe {self._tok('delay_edge', k[0])},{self._tok('delay_edge', k[1])}")
            self.s.write(f"{place}:TIMeout:AUTO ON")
            self.s.write(f"{place}:ENABle ON")
        return self._meas_places[key]

    def enable_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None):
        self._meas_place(kind, src, src2)

    def get_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None) -> float:
        return self._parse_float(self.s.query(f"{self._meas_place(kind, src, src2)}:RESult?"))

    def enable_measure_stats(self, on: bool = True) -> None:
        self.s.write(f"{self.MEAS_PLACE.format(n=1)}:STATistics {self._bstr(on)}")   # for all places

    def clear_measure_stats(self) -> None:
        for place in sorted(set(self._meas_places.values())) or [self.MEAS_PLACE.format(n=1)]:
            self.s.write(f"{place}:STATistics:RESet")

    def measure_stats(self, kind: Measure | str, src: str = "CHAN1") -> dict:
        place = self._meas_place(kind, src, None)
        return {stat: self._parse_float(self.s.query(f"{place}:RESult:{word}?"))
                for stat, word in self.TOKEN_MAP["meas_stat"].items()}

    def screenshot_png(self) -> bytes:
        self.s.write(":HCOP:DEV:LANG PNG")
        self.s.write(":HCOP:IMM")
        return self.resource_read_raw()
