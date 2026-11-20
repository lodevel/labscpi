# ruff: noqa: E701, E702
"""Keysight oscilloscope adapter — moved VERBATIM from
labscpi.oscilloscope_scpi. KeysightScope is the brand's ONE general adapter
(no MODEL_PATTERNS): it wins stage 1 of pick_adapter on the IDN vendor
field. KeysightSingleMath is a model adapter (the one-math 2000 X / 3000 X).
"""
from __future__ import annotations

import re

from .base import BaseAdapter, BrandAdapter, Measure, NotSupportedError

class KeysightScope(BrandAdapter):
    brand = "KEYSIGHT TECHNOLOGIES"
    vendor_aliases = ("KEYSIGHT", "AGILENT", "HEWLETT-PACKARD", "HP")

    TOKEN_MAP = BaseAdapter.TOKEN_MAP | {
        "math": BaseAdapter.TOKEN_MAP["math"] | {"SUBTRACT": "SUBT", "ABSOLUTE": "ABS"},
        "measure": BaseAdapter.TOKEN_MAP["measure"] | {
            "AVG": "VAV", "RMS": "VRMS", "TOP": "VTOP", "BASE": "VBASE", "PDUTY": "DUTY",
            # Keysight DSO/MSO hardware exposes bare :MEASure:DELay /
            # :MEASure:PHASe; no edge-locked items. Operator authors
            # the procedure with explicit edge (RR_/RF_/FR_/FF_) per
            # grammar; the wire layer collapses all 8 onto the bare
            # commands. The scope's last-configured edges (set earlier
            # in the procedure) carry the operator's edge intent.
            "RR_DELAY": "DELay", "RF_DELAY": "DELay",
            "FR_DELAY": "DELay", "FF_DELAY": "DELay",
            "RR_PHASE": "PHASe", "RF_PHASE": "PHASe",
            "FR_PHASE": "PHASe", "FF_PHASE": "PHASe",
            },
        "math_cmd": BaseAdapter.TOKEN_MAP["math_cmd"] | {"OPERATOR": "{ns}:OPERation"},
    }



    def screenshot_png(self) -> bytes:

        try:
            return self.s.query_ieee_block(":DISP:DATA? PNG", timeout_ms=10000)
        except Exception:
            raise

    def enable_measure(
            self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None
        ):
            t = self._meas_token(kind)
            need_two = self.MEAS_SIGNATURES.get(t, 1) == 2 or src2 is not None
            if need_two and not src2:
                src2 = "CHAN2"

            q = (
                f":MEASure:{t} {src},{src2}"
                if need_two
                else f":MEASure:{t} {src}"
            )
            
            try:
                self.s.write(q)
            except Exception:
                raise NotSupportedError(f"measurement {kind} not supported")
        

    def get_measure(
            self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None
        ) -> float:
            t = self._meas_token(kind)
            need_two = self.MEAS_SIGNATURES.get(t, 1) == 2 or src2 is not None
            if need_two and not src2:
                src2 = "CHAN2"

            q = (
                f":MEASure:{t}? {src},{src2}"
                if need_two
                else f":MEASure:{t}? {src}"
            )
            
            try:
                return self._parse_float(self.s.query(q))
            except Exception:
                raise NotSupportedError(f"measurement {kind} not supported")


    def get_trigger_status(self) -> bool:
        return self.s.query(":TER?").strip().endswith("1")

    # Math channels are FUNCtion<n>, also as a measure source: the 4-math 3000T / 4000 X / 6000 X,
    # where a bare :FUNCtion means FUNCtion2 (3000T X-Series Programmer's Guide, :FUNCtion<m>).
    MATH_TOKEN = "FUNCtion"


class KeysightSingleMath(KeysightScope):
    # InfiniiVision 2000 X / 3000 X (A models): one math function, named bare, also as a measure
    # source (2000 X-Series Programmer's Guide, :FUNCtion).
    MODEL_PATTERNS = (re.compile(r"^(DSO|MSO)-?X ?[23]\d{3}A$", re.I),)
    SINGLE_MATH = True
