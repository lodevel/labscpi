# ruff: noqa: E701, E702
"""Rigol oscilloscope adapters — moved VERBATIM from labscpi.oscilloscope_scpi.

RigolScope is the brand's ONE general adapter (no MODEL_PATTERNS); it wins
stage 1 of pick_adapter on the IDN vendor field. RigolMSO2k4k and RigolDS1000Z
are model adapters: they subclass RigolScope and compete only in stage 2, their
anchored MODEL_PATTERNS tested against the IDN model field.
"""
from __future__ import annotations

import re
from decimal import Decimal

from .base import BaseAdapter, BrandAdapter, MathOperator, NotSupportedError

class RigolScope(BrandAdapter):
    brand = "RIGOL"
    vendor_aliases = ("RIGOL TECHNOLOGIES",)


    TOKEN_MAP = BaseAdapter.TOKEN_MAP | {
        "math": BaseAdapter.TOKEN_MAP["math"] | {"SUBTRACT": "SUBT", "ABSOLUTE": "ABS"},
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

    def get_trigger_status(self):
        stat = self.s.query(":TRIG:STAT?").strip().endswith("STOP")
        return stat
        
    def force_trigger(self) -> None: self.s.write(":TFORCe")
    
    def set_time_position(self, sec: float) -> None:
        self.s.write(f":TIM:OFFS {sec}")

    # Trigger
    TRIG_LEVEL_CMD = ":TRIG:EDGE:LEVel"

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
    # Deliberate mechanical delta from the old module: the raw-IDN pattern
    # ",MSO?[24]\d{2}" (leading comma = a field boundary in the raw IDN)
    # becomes the model-field-anchored "^MSO?[24]\d{2}", because the new
    # pick_adapter tests MODEL_PATTERNS against the parsed MODEL field
    # only. EXACT consequence: identical selection on the model field, and
    # the old whole-IDN search's ability to hit a LOOKALIKE IN THE SERIAL
    # FIELD (a serial like "MS241..." also sits after a comma) is gone —
    # model-field scoping stops serial-field lookalike hits by
    # construction. That stray-hit behavior is subsumed by the quirk fix:
    # in the old selector any Rigol IDN already ended up on this class via
    # the vendor-alias fallback, so removing both defects together changes
    # exactly the pinned quirk cases and nothing else.
    # (No decorator: subclassing BrandAdapter IS registration — base.py.)
    MODEL_PATTERNS = (re.compile(r"^(DS|MSO)[24]\d{3}", re.I),)
    # DS/MSO2000(A) and DS/MSO4000. One math channel, named bare: measure source `MATH`
    # (DS2000 Programming Guide PGA13100-1110, :MEASure:SOURce p.2-248).
    SINGLE_MATH = True

    # Its math channel is the :CALCulate subsystem (DS2000 PG p.2-70 on): :CALCulate:MODE picks the
    # operation or OFF, and each operation has its own :SA / :SB sources and :VSCale / :VOFFset.
    # Math 1 only; another number keeps the generic numbered form, and the instrument answers.
    _CALC_MODE = {"ADD": "ADD", "SUBTRACT": "SUB", "MULTIPLY": "MULTiply", "DIVIDE": "DIVision"}

    def _calc_mode(self) -> str:
        # :CALCulate:MODE? returns ADD, SUB, MULT, DIV, FFT, LOG, ADV or OFF (p.2-71), each a valid header.
        return self.s.query(":CALCulate:MODE?").strip()

    def set_math_operator(self, math: int, op: MathOperator | str = MathOperator.ADD) -> None:
        if int(math) != 1:
            return super().set_math_operator(math, op)
        key = op.value if hasattr(op, "value") else str(op).upper()
        self._calc_op = self._CALC_MODE.get(key, key)
        self.s.write(f":CALCulate:MODE {self._calc_op}")                     # :CALCulate:MODE <mod> p.2-71

    def set_math_source(self, math: int, slot: int, src: str) -> None:
        if int(math) != 1:
            return super().set_math_source(math, slot, src)
        ab = {1: "SA", 2: "SB"}[slot]                                         # :CALCulate:ADD:SA / :SB p.2-73
        self.s.write(f":CALCulate:{self._calc_mode()}:{ab} {self.source_token(src)}")

    def set_channel_scale(self, ch: int, v_per_div: float, *, math: bool = False) -> None:
        if not (math and ch == 1):
            return super().set_channel_scale(ch, v_per_div, math=math)
        self.s.write(f":CALCulate:{self._calc_mode()}:VSCale {v_per_div}")   # :CALCulate:ADD:VSCale p.2-76

    def get_channel_scale(self, ch: int, *, math: bool = False) -> float:
        if not (math and ch == 1):
            return super().get_channel_scale(ch, math=math)
        return float(self.s.query(f":CALCulate:{self._calc_mode()}:VSCale?"))

    def set_channel_offset(self, ch: int, volts: float, *, math: bool = False) -> None:
        if not (math and ch == 1):
            return super().set_channel_offset(ch, volts, math=math)
        self.s.write(f":CALCulate:{self._calc_mode()}:VOFFset {volts}")      # :CALCulate:ADD:VOFFset p.2-77

    def get_channel_offset(self, ch: int, *, math: bool = False) -> float:
        if not (math and ch == 1):
            return super().get_channel_offset(ch, math=math)
        return float(self.s.query(f":CALCulate:{self._calc_mode()}:VOFFset?"))

    def set_channel_enabled(self, ch: int, on: bool, *, math: bool = False) -> None:
        if not (math and ch == 1):
            return super().set_channel_enabled(ch, on, math=math)
        # On: the operation this driver set, else the scope's own (OFF leaves it off: none defined).
        mode = (getattr(self, "_calc_op", None) or self._calc_mode()) if on else "OFF"
        self.s.write(f":CALCulate:MODE {mode}")                               # :CALCulate:MODE p.2-71

    def is_channel_enabled(self, ch: int, *, math: bool = False) -> bool | None:
        if not (math and ch == 1):
            return super().is_channel_enabled(ch, math=math)
        return self._calc_mode().upper() != "OFF"


class RigolDS1000Z(RigolScope):
    # DS/MSO1000Z (and -E): one math channel, named bare: :MATH:DISPlay, :MATH:SCALe, :MATH:OFFSet,
    # measure source MATH (DS1000Z-E Programming Guide, p.2-80, p.2-82, p.2-103).
    MODEL_PATTERNS = (re.compile(r"^(DS|MSO)1\d{3}Z", re.I),)
    SINGLE_MATH = True
