# ruff: noqa: E701, E702
"""labscpi.oscilloscope.base — session, base/brand adapters, enums, errors.

The base adapter builds its commands from tokens and class attributes, which a
brand or model adapter changes where its instrument differs. Brand adapters
register themselves by subclassing BrandAdapter (``__init_subclass__``, the
``_ADAPTERS`` registry below); the package's ``pick_adapter`` chooses one.
"""
from __future__ import annotations

import dataclasses
import functools
import logging
import re
from enum import Enum
from typing import Any, Optional

# ---------------------------
# Enums
# ---------------------------
class Measure(Enum):
    # Voltage
    VPP = "VPP"; VMAX = "VMAX"; VMIN = "VMIN"; TOP = "TOP"; BASE = "BASE"
    AVG = "AVG"; RMS = "RMS"
    # Time / freq
    FREQ = "FREQ"; PERIOD = "PERIOD"
    RISE = "RISE"; FALL = "FALL"
    PDUTY = "PDUTY"; NDUTY = "NDUTY"
    PWID = "PWID";  NWID = "NWID"
    # Cross/sync — edge-locked dual-source variants only (Rigol token
    # convention; <s1><s2>: R=rising, F=falling). Bare DELAY / PHASE
    # are intentionally NOT exposed: they leave edge intent implicit,
    # which can't survive adapters that map to bare hardware commands
    # without knowing what the operator meant. The grammar enforces the
    # explicit form at parse time (SCP_DELAY_PHASE_REQUIRES_EDGE).
    RR_DELAY = "RR_DELAY"; RF_DELAY = "RF_DELAY"
    FR_DELAY = "FR_DELAY"; FF_DELAY = "FF_DELAY"
    RR_PHASE = "RR_PHASE"; RF_PHASE = "RF_PHASE"
    FR_PHASE = "FR_PHASE"; FF_PHASE = "FF_PHASE"

class ChannelUnit(Enum):
    VOLT = "VOLT"
    AMP = "AMP"


class TriggerSweepMode(Enum):
    AUTO = "AUTO"
    NORM = "NORM"
    SINGLE = "SINGLE"


class TriggerSlope(Enum):
    POS = "POS"      # rising edge
    NEG = "NEG"      # falling edge
    BOTH = "BOTH"    # either edge (SCPI standard token; some brands need override, e.g. Rigol -> RFAL)


class MathOperator(Enum):
    ADD = "ADD"
    SUBTRACT = "SUBTRACT"
    MULTIPLY = "MULTIPLY"
    DIVIDE = "DIVIDE"
    INTEGRATE = "INTEGRATE"
    DIFFERENTIATE = "DIFFERENTIATE"
    FFT = "FFT"
    FFT_PHASE = "FFT_PHASE"
    SQRT = "SQRT"
    MAGNIFY = "MAGNIFY"
    ABSOLUTE = "ABSOLUTE"
    SQUARE = "SQUARE"
    LN = "LN"
    LOG = "LOG"
    EXP = "EXP"
    TEN = "TEN"
    LOWPASS = "LOWPASS"
    HIGHPASS = "HIGHPASS"
    BANDPASS = "BANDPASS"
    AVERAGE = "AVERAGE"
    LINEAR = "LINEAR"
    MAXIMUM = "MAXIMUM"
    MINIMUM = "MINIMUM"
    PEAK = "PEAK"
    MAXHOLD = "MAXHOLD"
    MINHOLD = "MINHOLD"
    TREND = "TREND"
    BTIMING = "BTIMING"
    BSTATE = "BSTATE"
    SERCHART = "SERCHART"

# A source as a procedure names it: CHAN<n> (analog) or MATH<n> (math).
SOURCE_RE = re.compile(r"(CHAN|MATH)([1-9][0-9]*)")

# ---------------------------
# Exceptions
# ---------------------------
class ScopeError(Exception): ...
class NotConnectedError(ScopeError): ...
class SCPIError(ScopeError): ...
class NotSupportedError(ScopeError): ...
class RangeError(ScopeError): ...

# ---------------------------
# Utilities
# ---------------------------
def with_retries(max_retries: int = 1, delay: float = 0.0):
    import time
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(self, *a, **k):
            last = None
            for attempt in range(max_retries + 1):
                try:
                    return fn(self, *a, **k)
                except (SCPIError, OSError) as e:
                    last = e
                    if attempt < max_retries:
                        if getattr(self, "logger", None):
                            self.logger.debug("%s failed: %s (retry %d/%d)",
                                              fn.__name__, e, attempt + 1, max_retries)
                        if delay:
                            time.sleep(delay)
                        continue
                    raise
            raise last
        return wrapper
    return deco

def require_connected(fn):
    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        if not self._connected:
            raise NotConnectedError("Instrument not connected. Call connect() first.")
        return fn(self, *a, **k)
    return wrapper

# ---------------------------
# Session wrapper (mirrors PSU style)
# ---------------------------
@dataclasses.dataclass
class _Session:
    resource: Any
    check_errors: bool = True
    wait_opc: bool = True
    logger: Optional[logging.Logger] = None
    _last_cmd: Optional[str] = None

    def __init__(self, resource, check_errors=True, wait_opc=True, logger=None):
        self.resource = resource
        self.check_errors = check_errors
        self.wait_opc = wait_opc
        self.logger = logger
        self._last_cmd = None

    def write(self, cmd: str) -> None:
        self._last_cmd = cmd
        if self.logger: self.logger.debug("→ %s", cmd)
        try:
            self.resource.write(cmd)
        except Exception as e:
            msg = self._quick_scpi_recover()
            if msg and self._is_unsupported_msg(msg):
                raise NotSupportedError(f"Unsupported command after '{cmd}': {msg}") from e
            if msg:
                raise SCPIError(f"Instrument error after '{cmd}': {msg}") from e
            raise
        
        if self.check_errors: self._drain_error_queue()
        if self.wait_opc:
            self.query("*OPC?")
            if self.check_errors: self._drain_error_queue()


    def query(self, cmd: str) -> str:
        if self.logger: self.logger.debug("? %s", cmd)
        try:
            resp = self.resource.query(cmd)
        except Exception as e:
            msg = self._quick_scpi_recover()
            if msg and self._is_unsupported_msg(msg):
                raise NotSupportedError(f"Unsupported query after '{cmd}': {msg}") from e
            if msg:
                raise SCPIError(f"Instrument error after '{cmd}': {msg}") from e
            raise
        
        if self.logger: self.logger.debug("← %s", resp.strip())
        if self.check_errors and not cmd.strip().upper().startswith("SYST:ERR?"):
            self._drain_error_queue()
        return resp

    def _drain_error_queue(self) -> None:
        try:
            for _ in range(16):
                s = self.resource.query("SYST:ERR?").strip()
                if self.logger:
                    self.logger.debug("ERR? %s", s)
                if not s:
                    break
                code_str = s.split(",")[0].strip()
                try:
                    code = int(code_str)   # handles "0", "+0", "-200", etc.
                except ValueError:
                    # if parsing fails, assume nonzero
                    code = 1
                if code == 0:
                    break

                raise SCPIError(f"Instrument error after '{self._last_cmd}': {s}")
        except SCPIError:
            raise
        except Exception as e:
            if self.logger:
                self.logger.debug("Error queue check skipped: %s", e)

    from contextlib import contextmanager

    @contextmanager
    def suspend_checks(self):
        old_err, old_opc = self.check_errors, self.wait_opc
        self.check_errors, self.wait_opc = False, False
        try:
            yield
        finally:
            self.check_errors, self.wait_opc = old_err, old_opc

    @contextmanager
    def suspend_opc(self):
        """Temporarily disable *OPC? waiting but keep error checks."""
        old_opc = self.wait_opc
        self.wait_opc = False
        try:
            yield
        finally:
            self.wait_opc = old_opc


    def query_ieee_block(self, cmd: str, timeout_ms: int = 10000) -> bytes:
        r = self.resource
        with self.suspend_checks():
            # save + disable read termination
            old_rt = getattr(r, "read_termination", None)
            old_to = r.timeout
            try:
                if hasattr(r, "read_termination"):
                    r.read_termination = None
                r.timeout = timeout_ms

                r.write(cmd)

                # read header: '#' + <ndigits> + <len>
                h = r.read_bytes(2)  # b"#" + digit
                if not h.startswith(b"#"):
                    raise SCPIError(f"bad block header start: {h!r}")
                nd = int(h[1:2])               # number of digits
                ln = int(r.read_bytes(nd).decode("ascii"))  # payload length

                # read payload of exact length
                data = r.read_bytes(ln)

                # optional terminator consume
                try:
                    r.read_bytes(1)
                except Exception:
                    pass

                return data
            finally:
                r.timeout = old_to
                try:
                    if hasattr(r, "read_termination"):
                        r.read_termination = old_rt
                except Exception:
                    pass

    # --- Minimal SCPI recovery (no I/O flushing, no retries) ---
    def _quick_scpi_recover(self) -> str | None:
        """Try one ERR? then *CLS with short timeout. Never raises."""
        try:
            old = getattr(self.resource, "timeout", None)
            if old is not None:
                try: self.resource.timeout = 100
                except Exception: old = None
            try:
                msg = self.resource.query("SYST:ERR?").strip()
            except Exception:
                msg = None
            try:
                self.resource.write("*CLS")
            except Exception:
                pass
            return msg
        except Exception:
            return None
        finally:
            if 'old' in locals() and old is not None:
                try: self.resource.timeout = old
                except Exception: pass


    def wait_opc_once(self, timeout_ms: int = 10000) -> bool:
        """Block on *OPC? with a temporary timeout. Returns True if OPC=1."""
        r = self.resource
        with self.suspend_checks():
            old = getattr(r, "timeout", None)
            try:
                if old is not None:
                    r.timeout = timeout_ms
                return self.resource.query("*OPC?").strip().startswith("1")
            except Exception:
                return False
            finally:
                if old is not None:
                    try: r.timeout = old
                    except Exception: pass


    @staticmethod
    def _is_unsupported_msg(msg: str) -> bool:
        u = msg.upper()
        return any(tok in u for tok in ("-113", "UNDEFINED HEADER", "HEADER NOT RECOGNIZED",
                                        "-102", "SYNTAX ERROR", "COMMAND ERROR", "-420","Query UNTERMINATED"))


# ---------------------------
# Base + Brand adapter pattern
# ---------------------------
class BaseAdapter:
    brand: str = "Generic"
    
    TOKEN_MAP = {
        "channel_unit": { "VOLT":"VOLT", "AMP":"AMP" },
        "measure": {
            "VPP":"VPP","VMAX":"VMAX","VMIN":"VMIN","TOP":"TOP","BASE":"BASE",
            "AVG":"AVER","RMS":"RMS","FREQ":"FREQ","PERIOD":"PER","RISE":"RIS","FALL":"FALL",
            "PDUTY":"PDUT","NDUTY":"NDUT","PWID":"PWID","NWID":"NWID",
            # Edge-locked dual-source delay/phase — Rigol-native tokens as the
            # cross-vendor default. Vendor adapters whose hardware lacks the
            # edge-locked SCPI items must override these 8 entries to map onto
            # whatever the instrument does expose (e.g. bare :MEAS:DEL on
            # Keysight + R&S — see KeysightScope / RohdeSchwarzScope below).
            "RR_DELAY":"RRDelay","RF_DELAY":"RFDelay","FR_DELAY":"FRDelay","FF_DELAY":"FFDelay",
            "RR_PHASE":"RRPHase","RF_PHASE":"RFPHase","FR_PHASE":"FRPHase","FF_PHASE":"FFPHase",
        },
        "trig_sweep": { "AUTO":"AUTO", "NORM":"NORM", "SINGLE":"SINGLE" },
        "slope": { "POS":"POS", "NEG":"NEG", "BOTH":"BOTH" },
        "math": {
            "ADD":"ADD","SUBTRACT":"SUBTract","MULTIPLY":"MULTiply","DIVIDE":"DIVide","INTEGRATE":"INTegrate",
            "DIFFERENTIATE":"DIFF","FFT":"FFT","FFT_PHASE":"FFTPhase","SQRT":"SQRT","MAGNIFY":"MAGNify",
            "ABSOLUTE":"ABSolute","SQUARE":"SQUare","LN":"LN","LOG":"LOG","EXP":"EXP","TEN":"TEN",
            "LOWPASS":"LOWPass","HIGHPASS":"HIGHpass","BANDPASS":"BANDpass","AVERAGE":"AVERage","LINEAR":"LINear",
            "MAXIMUM":"MAXimum","MINIMUM":"MINimum","PEAK":"PEAK","MAXHOLD":"MAXHold","MINHOLD":"MINHold",
            "TREND":"TRENd","BTIMING":"BTIMing","BSTATE":"BSTate","SERCHART":"SERChart"
        },
        # optional families you can add later:
        # "coupling": {"DC":"DC","AC":"AC","GND":"GND"},
        # "source": {"CHAN":"CH","MATH":"MA"}  (a source's word where it differs from the channel token)
        # "trig_input": {"EXT":"5"}  ({input} of TRIG_LEVEL_CMD where the source has no number)
    }

    def __init__(self, s: _Session, idn: str):
        self.s = s
        self.idn = idn
        self.REV_TOKEN_MAP = {fam:{v:k for k,v in m.items()} for fam,m in self.TOKEN_MAP.items()}
        # A reversed family must not map two values to one token. `measure` is never reversed, and
        # some brands put the eight edge-locked delay/phase kinds on one token on purpose.
        for fam,m in self.TOKEN_MAP.items():
            if fam != "measure" and len(set(m.values())) != len(m): raise ValueError(f"{fam} tokens must be unique")


    @staticmethod
    def _bstr(on: bool) -> str: return "ON" if on else "OFF"

    @staticmethod
    def _key(v) -> str:
        """A token family's key for ``v``: an enum's value, or the text upper-cased."""
        return v.value if hasattr(v, "value") else str(v).upper()

    def _tok(self, family: str, v, *, strict: bool = True) -> str:
        k = self._key(v)
        fam = self.TOKEN_MAP.get(family, {})
        if not strict:
            return fam.get(k, k)  # passthrough if unmapped
        try:
            return fam[k]
        except KeyError:
            raise NotSupportedError(f"unknown {family} token: {k}")

    
    def _untok(self, family: str, vendor_token: str, *, passthrough=True):
        t = vendor_token.strip()
        m = self.REV_TOKEN_MAP.get(family, {})
        if t in m: return m[t]
        return t if passthrough else (_ for _ in ()).throw(NotSupportedError(f"unknown {family} vendor token: {t}"))

    def set_channel_enabled(self, ch: int, on: bool, *, math: bool = False) -> None:
        """Show/hide a channel (an analog one, or math channel ``ch`` with ``math=True``) on screen."""
        if math and not on and "{mode}" in self._math_template("SHOW", ch):
            self.math_mode()    # once hidden the scope reads OFF: its operation is kept to show it again
        self.s.write(self._cmd("SHOW" if on else "HIDE", ch, math))

    def is_channel_enabled(self, ch: int, *, math: bool = False) -> bool | None:
        return self.s.query(self._cmd("SHOWN", ch, math)).strip().upper() not in ("0", "OFF")


    # Timebase
    def set_time_scale(self, sec_per_div: float) -> None:
        self.s.write(f":TIM:SCAL {sec_per_div}")

    def get_time_scale(self) -> float:
        return float(self.s.query(":TIM:SCAL?"))

    def set_time_position(self, sec: float) -> None:
        self.s.write(f":TIM:POS {sec}")

    # Vertical
    # Channel commands, templates filled with {chan}: the channel token (CHAN<n>, or the model's
    # math channel). A math channel's may name {mode}, the operation its commands go under,
    # {slot} 1 or 2 ({ab} A or B), and DEFINE is a one-command definition {op}({a},{b}) where
    # the model has one (else None).
    CHANNEL_CMD = {
        "SCALE": ":{chan}:SCAL", "OFFSET": ":{chan}:OFFS",
        "SHOW": ":{chan}:DISP ON", "HIDE": ":{chan}:DISP OFF", "SHOWN": ":{chan}:DISP?",
    }
    MATH_CMD = CHANNEL_CMD | {"SOURCE": ":{chan}:SOUR{slot}", "OPERATOR": ":{chan}:OPER", "DEFINE": None}
    # MATH_TOKEN: a model's math-channel token, the number following it.
    # SINGLE_MATH: a model with one math channel, which its manual names bare (`MATH`, not
    # `MATH1`); a higher number is still sent numbered, in the common form, and the instrument answers.
    # MATH_MODE_QUERY: a model naming its math commands by the operation ({mode}): the one this
    # driver set, else the scope's (read once, while it is not OFF).
    # OFFSET_SIGN: an offset is the voltage at the centre of the screen (offset=1 V: the centre line
    # reads 1 V, as SCPI's reference offset); a model whose own offset moves the trace instead (-1)
    # has its sign flipped.
    OFFSET_SIGN = 1
    MATH_TOKEN = "MATH"
    SINGLE_MATH = False
    MATH_MODE_QUERY: str | None = None
    _math_mode: str | None = None

    def math_mode(self) -> str:
        if self._math_mode is None:
            mode = self.s.query(self.MATH_MODE_QUERY).strip()
            if mode.upper() != "OFF":
                self._math_mode = mode
            return mode
        return self._math_mode

    def _math_template(self, name: str, ch: int) -> str:
        return (BaseAdapter if self.SINGLE_MATH and ch != 1 else self).MATH_CMD[name]

    def _cmd(self, name: str, ch: int, math: bool = False, **fields) -> str:
        """Channel ``ch``'s ``name`` command from the model's template (CHANNEL_CMD, or MATH_CMD for
        a math channel; a one-math model's other numbers keep the common form)."""
        if not math:
            return self.CHANNEL_CMD[name].format(chan=self._chan(ch), **fields)
        template = self._math_template(name, ch)
        if "{mode}" in template:
            fields["mode"] = self.math_mode()
        return template.format(chan=self._chan(ch, True), **fields)

    def _chan(self, ch: int, math: bool = False) -> str:
        """Channel ``ch``'s token: ``CHAN<ch>``, or this model's math channel ``ch`` when ``math``."""
        if ch < 1: raise RangeError("channels are 1-based")
        if not math:
            return f"CHAN{ch}"
        return self.MATH_TOKEN if ch == 1 and self.SINGLE_MATH else f"{self.MATH_TOKEN}{ch}"

    def source_token(self, src: str) -> str:
        """A source as a procedure names it (``CHAN<n>``, ``MATH<n>``) -> this model's token; anything else as given."""
        m = SOURCE_RE.fullmatch(src)
        if not m:
            return src
        word = self.TOKEN_MAP.get("source", {}).get(m.group(1))
        return f"{word}{m.group(2)}" if word else self._chan(int(m.group(2)), m.group(1) == "MATH")

    def get_channel_scale(self, ch: int, *, math: bool = False) -> float:
        return float(self.s.query(f"{self._cmd('SCALE', ch, math)}?"))

    def get_channel_offset(self, ch: int, *, math: bool = False) -> float:
        return float(self.s.query(f"{self._cmd('OFFSET', ch, math)}?")) * self.OFFSET_SIGN or 0.0

    def set_channel_scale(self, ch: int, v_per_div: float, *, math: bool = False) -> None:
        self.s.write(f"{self._cmd('SCALE', ch, math)} {v_per_div}")

    def set_channel_offset(self, ch: int, volts: float, *, math: bool = False) -> None:
        volts = volts * self.OFFSET_SIGN or 0.0         # (a zero is 0.0, never -0.0)
        self.s.write(f"{self._cmd('OFFSET', ch, math)} {volts}")

    def set_channel_coupling(self, ch: int, mode: str) -> None:
        token = self._tok('coupling', mode, strict=False)
        self.s.write(f":{self._chan(ch)}:COUP {token}")


    UNIT_LETTERS = {"V": "VOLT", "A": "AMP"}    # a unit's letter, as a procedure writes it

    def set_channel_units(self, ch: int, unit: ChannelUnit | str) -> None:
        key = self._key(unit)
        token = self._tok('channel_unit', self.UNIT_LETTERS.get(key, key))
        self.s.write(f":{self._chan(ch)}:UNITs {token}")

    def get_channel_units(self, ch: int) -> ChannelUnit | str:
        token = self.s.query(f":{self._chan(ch)}:UNITs?")
        return self._untok('channel_unit', token)


    #Probe
    def set_probe_attenuation(self, ch: int, factor: float) -> None: 
        self.s.write(f":{self._chan(ch)}:PROBe {factor}")

    def get_probe_attenuation(self, ch: int) -> float: 
        return float(self.s.query(f":{self._chan(ch)}:PROBe?"))

    def set_probe_sensitivity(self, ch: int, v_per_a: float) -> None: 
        self.set_probe_attenuation(ch, 1/v_per_a)

    def get_probe_sensitivity(self, ch: int) -> float: 
        return 1/self.get_probe_attenuation(ch)

    # Trigger
    # The commands differ by brand (RigolScope: the level). TRIG_LEVEL_CMD may name its input,
    # {input}: an analog source's number, else TOKEN_MAP "trig_input" (else the source itself).
    TRIG_TYPE_CMD = ":TRIG:MODE EDGE"
    TRIG_SOURCE_CMD = ":TRIG:EDGE:SOUR"
    TRIG_LEVEL_CMD = ":TRIG:LEV"
    TRIG_SLOPE_CMD = ":TRIG:EDGE:SLOP"
    TRIG_SWEEP_CMD = ":TRIG:SWE"

    def set_trigger(self, *, edge_src: str, level: float | None = None, slope: TriggerSlope | str | None = None) -> None:
        """Edge trigger on ``edge_src``. A ``level`` / ``slope`` left None is not written: the scope keeps its own."""
        src = self.source_token(edge_src)
        self.s.write(self.TRIG_TYPE_CMD)
        self.s.write(f"{self.TRIG_SOURCE_CMD} {src}")
        if level is not None:
            m = SOURCE_RE.fullmatch(edge_src)
            inp = m.group(2) if m and m.group(1) == "CHAN" else self.TOKEN_MAP.get("trig_input", {}).get(src, src)
            self.s.write(f"{self.TRIG_LEVEL_CMD.format(input=inp)} {level}")
        if slope is not None:
            self.s.write(f"{self.TRIG_SLOPE_CMD} {self._tok('slope', slope)}")

    def set_trigger_sweep(self, mode: TriggerSweepMode | str) -> None:
        token = self._tok('trig_sweep', mode)
        self.s.write(f"{self.TRIG_SWEEP_CMD} {token}")

    def get_trigger_sweep(self) -> TriggerSweepMode | str:
        tok = self.s.query(f"{self.TRIG_SWEEP_CMD}?").strip()
        return self._untok('trig_sweep', tok)

    # Trigger status: TRIG_STATUS_QUERY answers one of TRIG_DONE once a trigger occurred
    # (:TER? returns "1" when a trigger event occurred since last clear, and clears it).
    TRIG_STATUS_QUERY = ":TER?"
    TRIG_DONE: tuple[str, ...] = ("1", "ON", "TRUE")
    TRIG_FORCE_CMD = ":TRIGger:FORCe"

    def get_trigger_status(self) -> bool:
        """True if a trigger occurred since last read."""
        return self.s.query(self.TRIG_STATUS_QUERY).strip().upper().startswith(self.TRIG_DONE)
    






     # Run/stop

    def run(self) -> None:  self.s.write(":RUN")
    def stop(self) -> None: self.s.write(":STOP")
    def single(self) -> None:
        with self.s.suspend_opc():
            self.s.write(":SING")
            self.get_trigger_status()  # clears TER

    def force_trigger(self) -> None: self.s.write(self.TRIG_FORCE_CMD)

    # Math: a math channel's definition (its display is the channel functions with math=True)
    def set_math_source(self, math: int, slot: int, src: str) -> None:
        if slot not in (1, 2): raise ValueError("slot must be 1 or 2")
        cmd = self._cmd("SOURCE", int(math), True, slot=slot, ab="AB"[slot - 1])
        self.s.write(f"{cmd} {self.source_token(src)}")

    def set_math_operator(self, math: int, op: MathOperator | str = MathOperator.ADD) -> None:
        token = self._tok('math', op)
        if self.MATH_MODE_QUERY and int(math) == 1:
            self._math_mode = token                    # the operation its math commands are named by
        self.s.write(f"{self._cmd('OPERATOR', int(math), True)} {token}")

    def set_math_function(self, math: int, op: MathOperator | str, src_a: str, src_b: str) -> None:
        """Math channel ``math`` = ``src_a <op> src_b`` (sources CHAN<n> / MATH<n>): the model's one
        DEFINE command where it has one, else its operation then its two sources."""
        if self.MATH_CMD["DEFINE"]:
            self.s.write(self._cmd("DEFINE", int(math), True, op=self._tok('math', op),
                                   a=self.source_token(src_a), b=self.source_token(src_b)))
            return
        self.set_math_operator(math, op)
        self.set_math_source(math, 1, src_a)
        self.set_math_source(math, 2, src_b)



    def _meas_token(self, kind: Measure | str) -> str:
        try:
            return self._tok('measure', kind)
        except NotSupportedError:
            raise NotSupportedError(f"unknown measure kind: {kind}")

    # SCPI's "no value" (9.91E37, the 9.9E37 family) is NaN: a reading the engine never passes.
    SCPI_NO_VALUE = 9.9e37

    def _parse_float(self, s: str) -> float:
        m = re.search(r'[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?', s)
        if not m: raise SCPIError(f"no numeric value in {s!r}")
        value = float(m.group(0))
        return float("nan") if abs(value) >= self.SCPI_NO_VALUE else value

# kinds (Measure names) that take two sources
    MEAS_SIGNATURES: dict[str, int] = {
        "RR_DELAY": 2, "RF_DELAY": 2, "FR_DELAY": 2, "FF_DELAY": 2,
        "RR_PHASE": 2, "RF_PHASE": 2, "FR_PHASE": 2, "FF_PHASE": 2,
    }

    def _second_source(self, kind: Measure | str, src2: str | None) -> str | None:
        """The second source: ``src2`` as given; CHAN2 when it is empty or a two-source kind leaves it out; else None."""
        if src2 is None and self.MEAS_SIGNATURES.get(self._key(kind), 1) != 2:
            return None
        return src2 or self.source_token("CHAN2")

    def enable_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None):
        t = self._meas_token(kind)
        src2 = self._second_source(kind, src2)
        need_two = src2 is not None
        forms_1 = (
            f":MEAS:ITEM {t},{src}",
            f":MEAS:{t} {src}",
            f":MEAS:{t} {src},DEF,DEF",
        )
        forms_2 = (
            f":MEAS:ITEM {t},{src},{src2}",
            f":MEAS:{t} {src},{src2}",
            f":MEAS:{t} {src},{src2},DEF,DEF",
        )
        last_exc = None
        for q in (forms_2 if need_two else forms_1):
            try:
                self.s.write(q); return
            except Exception as e:
                last_exc = e
                continue
        raise NotSupportedError(f"measurement {kind} not supported: {last_exc}")

    def get_measure(self, kind: Measure | str, src: str = "CHAN1", src2: str | None = None) -> float:
        t = self._meas_token(kind)
        src2 = self._second_source(kind, src2)
        two = src2 is not None
        forms_1 = (
            f":MEAS:ITEM? {t},{src}",
            f":MEAS:{t}? {src}",
            f":MEAS:{t}? {src},DEF,DEF",
        )
        forms_2 = (
            f":MEAS:ITEM? {t},{src},{src2}",
            f":MEAS:{t}? {src},{src2}",
            f":MEAS:{t}? {src},{src2},DEF,DEF",
        )
        for q in (forms_2 if two else forms_1):
            try:
                return self._parse_float(self.s.query(q))
            except Exception:
                continue
        raise NotSupportedError(f"measurement {kind} not supported")

    def enable_measure_stats(self, on: bool = True) -> None:
        for cmd in (":MEAS:STAT ON", ":MEAS:STAT:STATE ON"):
            try:
                self.s.write(cmd if on else cmd.replace("ON","OFF")); return
            except Exception: continue
        raise NotSupportedError("measure stats toggle not supported")
    
    def clear_measures(self) -> None:
        
        try: self.s.write(":MEASure:CLEar"); return
        except Exception:
            raise NotSupportedError("measures clear not supported")

    def clear_measure_stats(self) -> None:
        for cmd in (":MEAS:STAT:CLEAR", ":MEAS:STAT:RES"):
            try: self.s.write(cmd); return
            except Exception: continue
        raise NotSupportedError("measure stats clear not supported")

    def measure_stats(self, kind: Measure | str, src: str = "CHAN1") -> dict:
        t = self._meas_token(kind)
        for q in (f":MEAS:STAT:ITEM? {t},{src}",
                  f":MEAS:STAT:ITEM? {t},{src},ALL"):
            try:
                resp = self.s.query(q).strip()
                vals = [self._parse_float(x) for x in resp.replace(";",",").split(",")]
                if len(vals) >= 4:
                    return {"MEAN":vals[0], "MIN":vals[1], "MAX":vals[2], "STD":vals[3]}
            except Exception:
                continue
        raise NotSupportedError("measure stats not supported")


    # Screenshot → PNG bytes
    def screenshot_png(self) -> bytes:
        for cmd in (":DISPlay:DATA? PNG,SCReen,ON",
                    ":DISP:DATA? PNG,SCREEN,ON",
                    ":DISP:DATA? PNG"):
            try:
                return self.s.query_ieee_block(cmd, timeout_ms=10000)
            except Exception:
                continue
        # Hardcopy fallback
        with self.s.suspend_checks():
            self.s.resource.write(":HCOPy:DEVice:LANGuage PNG")
            self.s.resource.write(":HCOPy:IMMediate")
            return self.resource_read_raw()

    def menu_off(self) -> None:
        try:
            self.s.write(":DISPlay:MENU OFF")
            return
        except Exception as e:
            raise NotSupportedError(f"menu off not supported: {e}")


    def resource_read_raw(self) -> bytes:
        # Use underlying VISA object directly to read binary block
        r = self.s.resource
        if hasattr(r, "read_raw"):
            return r.read_raw()
        # Fallback via query of arbitrary-length binary not supported → fail
        raise NotSupportedError("read_raw not available on this VISA resource")

    # Detection
    @staticmethod
    def matches(idn: str) -> bool:  # fallback
        return True

    def reset(self, opc_timeout_ms: int = 5000) -> None:
        """Hard reset the instrument and unblock Single-mode waits; the driver forgets the math
        operation it kept (the reset turns it off)."""
        self._math_mode = None
        # 1) device clear (ignore transport that lacks .clear)
        r = getattr(self.s, "resource", None)   # the session has neither a device clear nor a timeout: its resource has
        try:
            r.clear()               # pyvisa Resource.clear()
        except Exception:
            pass

        # 2) reset + clear status
        self.s.write("*RST")
        self.s.write("*CLS")

        # 3) probe readiness
        old = getattr(r, "timeout", None)
        try:
            if old is not None:
                r.timeout = max(old, opc_timeout_ms)    # never shorter than the scope's own timeout
            _ = self.s.query("*OPC?")
        finally:
            if old is not None:
                r.timeout = old

        # 4) optional: read one error to drain queue
        try:
            _ = self.s.query(":SYSTem:ERRor?")
        except Exception:
            pass


# ---------------------------
# Automatic adapter registry (file-drop contract, part 2 of 2)
# ---------------------------
# Every BrandAdapter SUBCLASS is appended here by __init_subclass__ the
# moment its `class` statement executes — subclassing IS registration.
# No decorator, no hand-kept list, no per-adapter import edit anywhere.
# (Part 1 is the pkgutil auto-import loop in the package __init__, which
# imports every sibling module so those class statements actually run.)
_ADAPTERS: list[type["BrandAdapter"]] = []


class BrandAdapter(BaseAdapter):
    brand: str | None = None
    vendor_aliases: tuple[str, ...] = ()

    def __init_subclass__(cls, **kwargs) -> None:
        # AUTO-REGISTRATION: fires for every subclass at class-definition
        # time — never for BrandAdapter itself (__init_subclass__ only
        # fires on subclasses). Intermediate vendor bases and series
        # classes register too: they are legitimate selection candidates.
        super().__init_subclass__(**kwargs)
        _ADAPTERS.append(cls)

    @classmethod
    def matches(cls, idn: str) -> bool:
        if cls is BrandAdapter: return False
        u = idn.upper()
        aliases = [cls.brand or ""] + list(cls.vendor_aliases)
        return any(a.upper() in u for a in aliases if a)
