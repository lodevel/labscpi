# ruff: noqa: E701, E702
"""Rigol oscilloscope adapters.

RigolScope is the brand's ONE general adapter (no MODEL_PATTERNS); it wins
stage 1 of pick_adapter on the IDN vendor field. RigolMSO2k4k and RigolDS1000Z
are model adapters: they subclass RigolScope and compete only in stage 2, their
anchored MODEL_PATTERNS tested against the IDN model field.
"""
from __future__ import annotations

import re
from decimal import Decimal

from .base import BaseAdapter, BrandAdapter, NotSupportedError

class RigolScope(BrandAdapter):
    brand = "RIGOL"
    vendor_aliases = ("RIGOL TECHNOLOGIES",)


    TOKEN_MAP = BaseAdapter.TOKEN_MAP | {
        "math": BaseAdapter.TOKEN_MAP["math"] | {"SUBTRACT": "SUBT", "DIVIDE": "DIV", "ABSOLUTE": "ABS"},
        "measure": BaseAdapter.TOKEN_MAP["measure"] | {
            "VPP": "VPP", "VMAX":"VMAX", "VMIN":"VMIN", "TOP":"VTOP", "BASE":"VBASE",
            "AVG":"VAVG", "RMS":"VRMS",
            "FREQ":"FREQ", "PERIOD":"PER",
            "RISE":"RTIMe", "FALL":"FTIMe",
            "PDUTY":"PDUTy", "NDUTY":"NDUTy",
            "PWID":"PWDIth", "NWID":"NWIDth",
            # (Edge-locked RR_/RF_/FR_/FF_DELAY|PHASE inherited from
            # BaseAdapter — Rigol tokens are the cross-vendor default.)
            },
        "slope": BaseAdapter.TOKEN_MAP["slope"] | {"BOTH": "RFAL"},
    }


    # Rigol-specific screenshot is robust
    # def screenshot_png(self) -> bytes:
        # self.s.write(":DISP:DATA? ON,0,PNG")
        # return self.resource_read_raw()

    # Some Rigol need channel select explicitly for coupling
    def set_channel_coupling(self, ch: int, mode: str) -> None:
        self.s.write(f":{self._chan(ch)}:COUP {mode.upper()}")

    def set_time_position(self, sec: float) -> None:
        self.s.write(f":TIM:OFFS {sec}")

    # Vertical: a Rigol offset shifts the signal (+1 V moves it up): the reference offset is its opposite.
    OFFSET_SIGN = -1

    # Trigger: a single acquisition is done when :TRIG:STAT? reads STOP.
    TRIG_LEVEL_CMD = ":TRIG:EDGE:LEVel"
    TRIG_FORCE_CMD = ":TFORCe"
    TRIG_STATUS_QUERY = ":TRIG:STAT?"
    TRIG_DONE = ("STOP",)

    # Math channels: the base MATH_TOKEN, ``MATH<n>`` (``:MATH<n>:SCALe``, measure source ``MATH<n>``).

    def clear_measures(self) -> None:
        
        try: self.s.write(":MEASure:CLEar ALL"); return
        except Exception:
            raise NotSupportedError("measures clear not supported")


    def enable_measure_stats(self, on: bool = True) -> None:
        for cmd in (":MEASure:STATistic:DISPlay ON"):
            try:
                self.s.write(cmd if on else cmd.replace("ON","OFF")); return
            except Exception: continue
        raise NotSupportedError("measure stats toggle not supported")

    def menu_off(self) -> None:
        try:
            self.s.write(":SYSTem:KEY:PRESs MOFF")
            return
        except Exception as e:
            raise NotSupportedError(f"menu off not supported: {e}")

        

    

    

    def set_probe_attenuation(self, ch: int, factor: float, *, snap: bool = False) -> None:
        d = Decimal(str(factor)).normalize()

        # Allowed probe attenuation factors
        _ALLOWED_FACTORS = tuple(Decimal(s) for s in
            ("0.01","0.02","0.05","0.1","0.2","0.5","1","2","5","10","20","50","100","200","500","1000"))

        def _fmt_num(x: Decimal) -> str:
            s = format(x.normalize(), "f")
            return s.rstrip("0").rstrip(".") if "." in s else s

        if snap:
            # snap to the nearest allowed value
            d = min(_ALLOWED_FACTORS, key=lambda a: abs(a - d))

        if d not in _ALLOWED_FACTORS:
            allowed = ", ".join(_fmt_num(a) for a in _ALLOWED_FACTORS)
            raise ValueError(f"factor must be one of {{{allowed}}}")

        self.s.write(f":{self._chan(ch)}:PROBe {_fmt_num(d)}")


class RigolMSO2k4k(RigolScope):
    # DS/MSO2000(A) and DS/MSO4000(E), matched on the model field.
    MODEL_PATTERNS = (re.compile(r"^(DS|MSO)[24]\d{3}", re.I),)

    # One math channel, named bare MATH as a measure source, set up in the :CALCulate subsystem:
    # :CALCulate:MODE picks the operation or OFF, and each operation has its own :SA / :SB sources
    # and :VSCale / :VOFFset (DS2000 Programming Guide, :CALCulate).
    SINGLE_MATH = True
    MATH_MODE_QUERY = ":CALCulate:MODE?"
    TOKEN_MAP = RigolScope.TOKEN_MAP | {
        "math": RigolScope.TOKEN_MAP["math"] | {"SUBTRACT": "SUB", "DIVIDE": "DIVision"},
    }
    MATH_CMD = RigolScope.MATH_CMD | {
        "SCALE": ":CALCulate:{mode}:VSCale", "OFFSET": ":CALCulate:{mode}:VOFFset",
        "SOURCE": ":CALCulate:{mode}:S{ab}", "OPERATOR": ":CALCulate:MODE",
        "SHOW": ":CALCulate:MODE {mode}", "HIDE": ":CALCulate:MODE OFF", "SHOWN": ":CALCulate:MODE?",
    }


class RigolDS1000Z(RigolScope):
    # DS/MSO1000Z (and -E): one math channel, named bare MATH, also as a measure source
    # (DS1000Z-E Programming Guide, :MATH).
    MODEL_PATTERNS = (re.compile(r"^(DS|MSO)1\d{3}Z", re.I),)
    SINGLE_MATH = True
