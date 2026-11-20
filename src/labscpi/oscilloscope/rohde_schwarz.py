"""Rohde & Schwarz oscilloscope adapter — moved VERBATIM from
labscpi.oscilloscope_scpi. RohdeSchwarzScope is the brand's ONE general
adapter (no MODEL_PATTERNS): it wins stage 1 of pick_adapter on the IDN
vendor field; there are no R&S model adapters yet.
"""
from __future__ import annotations

import re

from .base import BaseAdapter, BrandAdapter, MathOperator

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
        "measure": BaseAdapter.TOKEN_MAP["measure"] | {
            "RR_DELAY": "DEL", "RF_DELAY": "DEL",
            "FR_DELAY": "DEL", "FF_DELAY": "DEL",
            "RR_PHASE": "PHASe", "RF_PHASE": "PHASe",
            "FR_PHASE": "PHASe", "FF_PHASE": "PHASe",
        },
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
        m = re.fullmatch(r"(CHAN|MATH)([1-9][0-9]*)", src)
        return f"{'CH' if m.group(1) == 'CHAN' else 'MA'}{m.group(2)}" if m else src

    # A channel or math channel is shown with :STATe (CHANnel<m>:STATe, CALCulate:MATH<m>:STATe).
    def set_channel_enabled(self, ch: int, on: bool, *, math: bool = False) -> None:
        self.s.write(f":{self._chan(ch, math)}:STAT {self._bstr(on)}")

    def is_channel_enabled(self, ch: int, *, math: bool = False) -> bool | None:
        return self._parse_bool(self.s.query(f":{self._chan(ch, math)}:STAT?"))

    def screenshot_png(self) -> bytes:
        self.s.write(":HCOP:DEV:LANG PNG")
        self.s.write(":HCOP:IMM")
        return self.resource_read_raw()
