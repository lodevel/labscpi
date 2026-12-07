"""Signal generator errors, VISA session and adapters."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import wraps
from math import isfinite
from typing import NoReturn


class SignalGeneratorError(Exception): ...


class NotConnectedError(SignalGeneratorError): ...


class ChannelError(SignalGeneratorError): ...


class SCPIError(SignalGeneratorError): ...


class NotSupportedError(SignalGeneratorError): ...


class Waveform(str, Enum):
    SINE = "sine"
    SQUARE = "square"
    TRIANGLE = "triangle"
    RAMP = "ramp"
    PULSE = "pulse"
    NOISE = "noise"
    PRBS = "prbs"
    ARBITRARY = "arbitrary"
    DC = "dc"
    MULTITONE = "multitone"


class AmplitudeUnit(str, Enum):
    VPP = "VPP"
    VRMS = "VRMS"
    DBM = "DBM"


class Load(str, Enum):
    HIGH_Z = "high_z"


@dataclass(frozen=True)
class SequenceStep:
    waveforms: tuple[str, ...]
    repeat: int = 1
    wait_for: str | None = None
    next_step: int | None = None
    event_jump: int | None = None
    jump_immediate: bool = False
    markers: tuple[int, ...] = ()


def require_connected(fn):
    @wraps(fn)
    def wrapper(self, *args, **kwargs):
        if self._session is None:
            raise NotConnectedError("Instrument not connected. Call connect() first.")
        return fn(self, *args, **kwargs)

    return wrapper


def _number(value: float) -> str:
    number = float(value)
    if not isfinite(number):
        raise ValueError("Expected a finite number.")
    return format(number, ".15g")


def _on_off(on: bool) -> str:
    return "ON" if on else "OFF"


def _choice(value: str, commands: dict[str, str]) -> str:
    try:
        return commands[value.lower()]
    except KeyError:
        raise NotSupportedError(f"Unsupported setting: {value!r}") from None


class _Session:
    def __init__(self, resource, *, check_errors=True, wait_opc=True, logger=None):
        self.resource = resource
        self.check_errors = check_errors
        self.wait_opc = wait_opc
        self.logger = logger
        self.check_error = self._check_error

    def write(self, cmd: str, *, force_check: bool = False) -> None:
        if self.logger:
            self.logger.debug("→ %s", cmd)
        self.resource.write(cmd)
        self._after_write(cmd, force_check=force_check)

    def query(self, cmd: str) -> str:
        if self.logger:
            self.logger.debug("? %s", cmd)
        reply = self.resource.query(cmd)
        if self.logger:
            self.logger.debug("← %s", reply.strip())
        return reply

    def _after_write(self, cmd: str, *, force_check: bool = False) -> None:
        if self.wait_opc:
            self.query("*OPC?")
        if self.check_errors or force_check:
            self.check_error(cmd)

    def _check_error(self, cmd: str) -> None:
        status = self._query_status("*ESR?", cmd)
        errors = []
        if status & 0x20:
            errors.append("command syntax error")
        if status & 0x10:
            errors.append(f"execution error {self._query_status('EER?', cmd)}")
        if status & 0x04:
            errors.append(f"query error {self._query_status('QER?', cmd)}")
        if errors:
            raise SCPIError(f"Instrument error after {cmd!r}: {', '.join(errors)}")

    def _query_status(self, query: str, cmd: str) -> int:
        reply = self.query(query).strip()
        try:
            return int(reply)
        except ValueError:
            raise SCPIError(
                f"Invalid {query} response after {cmd!r}: {reply!r}"
            ) from None

    def write_binary(self, cmd: str, data: bytes) -> None:
        size = str(len(data)).encode("ascii")
        if self.logger:
            self.logger.debug("→ %s (%s bytes)", cmd, len(data))
        self.resource.write_raw(
            cmd.encode("ascii") + b"#" + str(len(size)).encode() + size + data + b"\n"
        )
        self._after_write(cmd)

    def query_binary(self, cmd: str, *, length: int | None = None) -> bytes:
        if self.logger:
            self.logger.debug("? %s", cmd)
        # Binary responses may contain LF and arrive without a terminator.
        with self.resource.read_termination_context(None):
            self.resource.write(cmd)
            if length is not None:
                return self.resource.read_bytes(length)
            header = self.resource.read_bytes(2)
            if header[:1] != b"#" or header[1:] not in b"123456789":
                raise SCPIError(f"Invalid binary header after {cmd!r}: {header!r}")
            length_field = self.resource.read_bytes(int(header[1:]))
            if not length_field.isdigit():
                raise SCPIError(
                    f"Invalid binary length after {cmd!r}: {length_field!r}"
                )
            size = int(length_field)
            return self.resource.read_bytes(size) if size else b""

    def write_setup(self, data: bytes) -> None:
        self.resource.write_raw(data)
        self._after_write("LRN")


class BaseAdapter:
    brand = "Generic"
    channel_count = 1
    #: Whether ``channel_count`` is the model's own (a model adapter's), not this default:
    #: ``SignalGenerator.safe_off_all`` tries channels 1 and 2 of a model it is not.
    channels_listed = False
    _setup_size = 3276

    def __init__(self, session: _Session, idn: str):
        self.s = session
        self.idn = idn

    # ----- lifecycle -----
    def startup(self) -> None:
        """Run after adapter selection."""

    def shutdown(self) -> None:
        """Run before VISA is closed."""

    def check_channel(self, channel: int) -> None:
        if not 1 <= channel <= self.channel_count:
            raise ChannelError(
                f"Expected a channel from 1 to {self.channel_count}, got {channel}."
            )

    def _sel(self, channel: int, *, force_check: bool = False) -> None:
        self.check_channel(channel)
        self.s.write(f"CHN {channel}", force_check=force_check)

    def _write(self, channel: int, *commands: str, force_check: bool = False) -> None:
        self._sel(channel, force_check=force_check)
        for command in commands:
            self.s.write(command, force_check=force_check)

    def safe_off(self, channel: int) -> None:
        self._write(channel, "OUTPUT OFF", force_check=True)

    def _unsupported(self, operation: str) -> NoReturn:
        raise NotSupportedError(f"{operation} is unavailable on {self.idn}.")

    def set_waveform(self, channel: int, waveform: Waveform | str) -> None:
        shapes = {
            "sine": "SINE",
            "square": "SQUARE",
            "triangle": "TRIANG",
            "ramp": "RAMP",
            "pulse": "PULSE",
            "noise": "NOISE",
            "prbs": "PRBSPN7",
            "arbitrary": "ARB",
        }
        if waveform.lower() == Waveform.DC:
            self.select_arbitrary(channel, "DC")
            return
        self._write(channel, f"WAVE {_choice(waveform, shapes)}")

    def set_frequency(
        self, channel: int, hz: float, *, waveform: Waveform | str = Waveform.SINE
    ) -> None:
        command = "PULSFREQ" if waveform.lower() == Waveform.PULSE else "FREQ"
        self._write(channel, f"{command} {_number(hz)}")

    def set_period(
        self, channel: int, seconds: float, *, waveform: Waveform | str = Waveform.SINE
    ) -> None:
        command = "PULSPER" if waveform.lower() == Waveform.PULSE else "PER"
        self._write(channel, f"{command} {_number(seconds)}")

    def set_amplitude(
        self, channel: int, value: float, unit: AmplitudeUnit | str = AmplitudeUnit.VPP
    ) -> None:
        unit = AmplitudeUnit(unit.upper())
        self._write(channel, f"AMPUNIT {unit.value}", f"AMPL {_number(value)}")

    def set_expected_load(self, channel: int, load: float | Load) -> None:
        value = "OPEN" if load == Load.HIGH_Z else _number(load)
        self._write(channel, f"ZLOAD {value}")

    def set_offset(self, channel: int, volts: float) -> None:
        self._write(channel, f"DCOFFS {_number(volts)}")

    def set_high_level(self, channel: int, volts: float) -> None:
        self._write(channel, f"HILVL {_number(volts)}")

    def set_low_level(self, channel: int, volts: float) -> None:
        self._write(channel, f"LOLVL {_number(volts)}")

    def set_phase(self, channel: int, degrees: float) -> None:
        self._write(channel, f"PHASE {_number(degrees)}")

    def set_square_duty_cycle(self, channel: int, percent: float) -> None:
        self._write(channel, f"SQRSYMM {_number(percent)}")

    def set_ramp_symmetry(self, channel: int, percent: float) -> None:
        self._write(channel, f"RMPSYMM {_number(percent)}")

    def set_pulse_width(self, channel: int, seconds: float) -> None:
        self._write(channel, f"PULSWID {_number(seconds)}")

    def set_pulse_duty_cycle(self, channel: int, percent: float) -> None:
        self._write(channel, f"PULSSYMM {_number(percent)}")

    def set_pulse_delay(self, channel: int, seconds: float) -> None:
        self._write(channel, f"PULSDLY {_number(seconds)}")

    def set_pulse_rise_time(self, channel: int, seconds: float) -> None:
        self._write(channel, f"PULSRISE {_number(seconds)}")

    def set_pulse_fall_time(self, channel: int, seconds: float) -> None:
        self._write(channel, f"PULSFALL {_number(seconds)}")

    def set_prbs_bit_rate(self, channel: int, bits_per_second: float) -> None:
        self._write(channel, f"PRBSBITRATE {_number(bits_per_second)}")

    def set_prbs_edge_time(self, channel: int, seconds: float) -> None:
        self._write(channel, f"PRBSEDGE {_number(seconds)}")

    def set_trigger_period(self, channel: int, seconds: float) -> None:
        self._write(channel, f"TRGPER {_number(seconds)}")

    def set_arb_dc_offset(self, channel: int, volts: float) -> None:
        self._write(channel, f"ARBDCOFFS {_number(volts)}")

    def output(self, channel: int, on: bool) -> None:
        self._write(channel, f"OUTPUT {_on_off(on)}")

    def set_sweep_enabled(self, channel: int, on: bool) -> None:
        self._write(channel, f"SWP {_on_off(on)}")

    def set_noise_enabled(self, channel: int, on: bool) -> None:
        self._write(channel, f"NOISADD {_on_off(on)}")

    def set_sync_enabled(self, channel: int, on: bool) -> None:
        self._write(channel, f"SYNCOUT {_on_off(on)}")

    def set_output_polarity(self, channel: int, mode: str) -> None:
        choices = {"normal": "NORMAL", "inverted": "INVERT"}
        self._write(channel, f"OUTPUT {_choice(mode, choices)}")

    def set_amplitude_range(self, channel: int, mode: str) -> None:
        choices = {"auto": "AUTO", "hold": "HOLD"}
        self._write(channel, f"AMPLRNG {_choice(mode, choices)}")

    def set_trigger_source(self, channel: int, mode: str) -> None:
        choices = {
            "internal": "INT",
            "external": "EXT",
            "other_channel": "CRC",
            "manual": "MAN",
        }
        self._write(channel, f"TRGSRC {_choice(mode, choices)}")

    def set_trigger_edge(self, channel: int, mode: str) -> None:
        choices = {"rising": "POS", "falling": "NEG"}
        self._write(channel, f"TRGPOL {_choice(mode, choices)}")

    def set_sync_source(self, channel: int, mode: str) -> None:
        choices = {
            "auto": "AUTO",
            "carrier": "CARRIER",
            "modulation": "MODULATION",
            "sweep": "SWEEP",
            "burst": "BURST",
            "trigger": "TRIGGER",
        }
        self._write(channel, f"SYNCTYPE {_choice(mode, choices)}")

    def set_trigger_output(self, channel: int, mode: str) -> None:
        choices = {
            "auto": "AUTO",
            "carrier": "CARRIER",
            "modulation": "MODULATION",
            "sweep": "SWEEP",
            "burst": "BURST",
            "trigger": "TRIGGER",
            "off": "OFF",
        }
        self._write(channel, f"TRGOUT {_choice(mode, choices)}")

    def set_burst_mode(self, channel: int, mode: str) -> None:
        choices = {
            "off": "OFF",
            "cycles": "NCYC",
            "gated": "GATED",
            "infinite": "INFINITE",
        }
        self._write(channel, f"BST {_choice(mode, choices)}")

    def set_modulation(self, channel: int, mode: str) -> None:
        choices = {
            "off": "OFF",
            "am": "AM",
            "fm": "FM",
            "pm": "PM",
            "pwm": "PWM",
            "sum": "SUM",
            "fsk": "FSK",
            "bpsk": "BPSK",
        }
        self._write(channel, f"MOD {_choice(mode, choices)}")

    def set_prbs_pattern(self, channel: int, polynomial: int) -> None:
        if polynomial not in (7, 9, 11, 15, 20, 23):
            raise NotSupportedError(f"Unsupported PRBS polynomial: {polynomial}")
        self._write(channel, f"WAVE PRBSPN{polynomial}")

    def set_noise_levels(
        self, channel: int, noise_percent: int, waveform_percent: int
    ) -> None:
        self._write(
            channel, f"NOISLVL {int(noise_percent)}", f"WAVELVL {int(waveform_percent)}"
        )

    def set_pulse_edge_range(self, channel: int, range_index: int) -> None:
        if range_index not in (1, 2, 3):
            raise ValueError("Expected pulse edge range 1, 2 or 3.")
        self._write(channel, f"PULSRANGE {range_index}")

    def configure_sweep(
        self,
        channel: int,
        start_hz: float,
        stop_hz: float,
        seconds: float,
        *,
        spacing: str = "linear",
        direction: str = "up",
        triggered: bool = False,
        marker_hz: float | None = None,
    ) -> None:
        scale = _choice(spacing, {"linear": "LIN", "logarithmic": "LOG"})
        slope = _choice(
            direction, {"up": "UP", "down": "DN", "up_down": "UPDN", "down_up": "DNUP"}
        )
        mode = "TRIG" if triggered else "CONT"
        commands = [
            f"SWPTYPE {scale}{slope}",
            f"SWPMODE {mode}",
            f"SWPBEGFREQ {_number(start_hz)}",
            f"SWPENDFREQ {_number(stop_hz)}",
            f"SWPTIME {_number(seconds)}",
        ]
        if marker_hz is not None:
            commands.append(f"SWPMKRFREQ {_number(marker_hz)}")
        commands.append(f"SWPMKR {_on_off(marker_hz is not None)}")
        self._write(channel, *commands)

    def configure_burst(
        self,
        channel: int,
        *,
        count: int | None = None,
        phase_degrees: float | None = None,
    ) -> None:
        commands = []
        if count is not None:
            commands.append(f"BSTCOUNT {int(count)}")
        if phase_degrees is not None:
            commands.append(f"BSTPHASE {_number(phase_degrees)}")
        if commands:
            self._write(channel, *commands)

    def configure_am(
        self,
        channel: int,
        depth_percent: float,
        *,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        self._analog_modulation(
            channel,
            "AM",
            source,
            shape,
            frequency_hz,
            f"MODAMDEPTH {_number(depth_percent)}",
        )

    def configure_fm(
        self,
        channel: int,
        deviation_hz: float,
        *,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        self._analog_modulation(
            channel,
            "FM",
            source,
            shape,
            frequency_hz,
            f"MODFMDEV {_number(deviation_hz)}",
        )

    def configure_pm(
        self,
        channel: int,
        deviation_degrees: float,
        *,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        self._analog_modulation(
            channel,
            "PM",
            source,
            shape,
            frequency_hz,
            f"MODPMDEV {_number(deviation_degrees)}",
        )

    def configure_sum(
        self,
        channel: int,
        level_percent: float,
        *,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        self._analog_modulation(
            channel,
            "SUM",
            source,
            shape,
            frequency_hz,
            f"MODSUMLEVEL {_number(level_percent)}",
        )

    def configure_pwm(
        self,
        channel: int,
        *,
        width_seconds: float | None = None,
        duty_percent: float | None = None,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        if (width_seconds is None) == (duty_percent is None):
            raise ValueError("Specify a PWM width or duty deviation.")
        if width_seconds is not None:
            command = f"MODPWMDEVWDT {_number(width_seconds)}"
        else:
            command = f"MODPWMDEVSYM {_number(duty_percent)}"
        self._analog_modulation(channel, "PWM", source, shape, frequency_hz, command)

    def configure_fsk(
        self,
        channel: int,
        hop_hz: float,
        *,
        source: str = "internal",
        rate_hz: float | None = None,
        edge: str = "rising",
    ) -> None:
        source_code = _choice(source, {"internal": "INT", "external": "EXT"})
        commands = [f"MODFSKSRC {source_code}", f"MODHOPFREQ {_number(hop_hz)}"]
        if rate_hz is not None:
            commands.append(f"MODFSKRATE {_number(rate_hz)}")
        if source_code == "EXT":
            slope = _choice(edge, {"rising": "POS", "falling": "NEG"})
            commands.append(f"MODPOLFSK {slope}")
        self._write(channel, *commands)

    def configure_bpsk(
        self,
        channel: int,
        phase_degrees: float,
        *,
        source: str = "internal",
        rate_hz: float | None = None,
        edge: str = "rising",
    ) -> None:
        source_code = _choice(source, {"internal": "INT", "external": "EXT"})
        commands = [
            f"MODBPSKSRC {source_code}",
            f"MODBPSKPHASE {_number(phase_degrees)}",
        ]
        if rate_hz is not None:
            commands.append(f"MODBPSKRATE {_number(rate_hz)}")
        if source_code == "EXT":
            slope = _choice(edge, {"rising": "POS", "falling": "NEG"})
            commands.append(f"MODPOLBPSK {slope}")
        self._write(channel, *commands)

    def trigger(self) -> None:
        self.s.write("*TRG")

    def align_phase(self) -> None:
        self.s.write("ALIGN")

    def reset(self) -> None:
        self.s.write("*RST")

    def set_tracking(self, mode: str) -> None:
        choices = {"off": "OFF", "equal": "EQUAL", "inverted": "INVERT"}
        self.s.write(f"TRACKING {_choice(mode, choices)}")

    def set_reference_clock(self, source: str) -> None:
        choices = {"internal": "INT", "external": "EXT"}
        self.s.write(f"CLKSRC {_choice(source, choices)}")

    def set_sync_role(self, role: str) -> None:
        choices = {"independent": "INDEP", "master": "MASTER", "slave": "SLAVE"}
        self.s.write(f"LOCKMODE {_choice(role, choices)}")

    def get_reference_clock(self) -> str:
        return _choice(
            self.s.query("CLKSRC?").strip(), {"int": "internal", "ext": "external"}
        )

    def set_output_coupling(self, on: bool) -> None:
        self.s.write(f"OUTPUTCPLNG {_on_off(on)}")

    def set_amplitude_coupling(self, on: bool) -> None:
        self.s.write(f"AMPLCPLNG {_on_off(on)}")

    def set_frequency_coupling(
        self,
        on: bool,
        *,
        ratio: float | None = None,
        offset_hz: float | None = None,
        pulse: bool = False,
    ) -> None:
        if ratio is not None and offset_hz is not None:
            raise ValueError("Specify a coupling ratio or frequency offset.")
        prefix = "PLSFRQCPL" if pulse else "FRQCPL"
        if ratio is not None:
            value = _number(ratio)
            self.s.write(f"{prefix}TYP RATIO")
            self.s.write(f"{prefix}RAT {value}")
        if offset_hz is not None:
            value = _number(offset_hz)
            self.s.write(f"{prefix}TYP OFFSET")
            self.s.write(f"{prefix}OFS {value}")
        self.s.write(f"{prefix}SWT {_on_off(on)}")

    def save_setup(self, slot: int) -> None:
        self.s.write(f"*SAV {int(slot)}")

    def recall_setup(self, slot: int) -> None:
        self.s.write(f"*RCL {int(slot)}")

    def capture_setup(self) -> bytes:
        data = self.s.query_binary("*LRN?", length=self._setup_size)
        if not data.startswith(b"LRN "):
            raise SCPIError("Invalid setup response.")
        return data

    def restore_setup(self, data: bytes) -> None:
        if len(data) != self._setup_size or not data.startswith(b"LRN "):
            raise ValueError("Expected a complete setup captured from the generator.")
        self.s.write_setup(data)

    def is_operation_complete(self) -> bool:
        return self.s.query("*OPC?").strip() == "1"

    def select_arbitrary(self, channel: int, name: str) -> None:
        if any(char in name for char in '"\r\n;'):
            raise ValueError("Invalid arbitrary waveform name.")
        builtins = {
            "DC",
            "SINC",
            "EXPRISE",
            "LOGRISE",
            "RAMPUP",
            "RAMPDN",
            "TRIANG",
            "SQUARE",
        }
        slots = {"ARB1", "ARB2", "ARB3", "ARB4"}
        token = name.upper() if name.upper() in builtins | slots else f'"{name}"'
        self._write(channel, f"ARBLOAD {token}")

    def get_arbitrary_info(self, slot: int) -> str:
        return self.s.query(f"{self._arb_slot(slot)}DEF?").strip()

    def download_arbitrary(self, slot: int) -> bytes:
        return self.s.query_binary(f"{self._arb_slot(slot)}?")

    def upload_arbitrary(self, slot: int, data: bytes) -> None:
        if not data or len(data) % 2:
            raise ValueError("Expected pairs of waveform sample bytes.")
        name = self._arb_slot(slot)
        info = self.get_arbitrary_info(slot)
        try:
            length = int(info.rsplit(",", 1)[-1].strip())
        except ValueError:
            raise SCPIError(f"Invalid waveform definition: {info!r}") from None
        if len(data) != length * 2:
            raise ValueError(f"Waveform slot {slot} expects {length} samples.")
        self.s.write_binary(f"{name} ", data)

    def resize_arbitrary(self, slot: int, sample_count: int) -> None:
        self.s.write(f"ARBRESIZE {self._arb_slot(slot)},{int(sample_count)}")

    def define_arbitrary(
        self, slot: int, name: str, *, interpolate: bool = True
    ) -> None:
        if any(char in name for char in '"\r\n;'):
            raise ValueError("Invalid arbitrary waveform name.")
        self.s.write(f'ARBDEF {self._arb_slot(slot)},"{name}",{_on_off(interpolate)}')

    def get_waveform(self, channel: int) -> Waveform:
        self._unsupported("get_waveform")

    def get_frequency(self, channel: int) -> float:
        self._unsupported("get_frequency")

    def get_amplitude(
        self, channel: int, unit: AmplitudeUnit | str = AmplitudeUnit.VPP
    ) -> float:
        self._unsupported("get_amplitude")

    def get_offset(self, channel: int) -> float:
        self._unsupported("get_offset")

    def get_expected_load(self, channel: int) -> float | Load:
        self._unsupported("get_expected_load")

    def is_output_on(self, channel: int) -> bool:
        self._unsupported("is_output_on")

    def set_output_limits(
        self, channel: int, low_volts: float, high_volts: float
    ) -> None:
        self._unsupported("set_output_limits")

    def set_sample_rate(self, channel: int, samples_per_second: float) -> None:
        self._unsupported("set_sample_rate")

    def set_noise_bandwidth(self, channel: int, hz: float) -> None:
        self._unsupported("set_noise_bandwidth")

    def set_harmonics(
        self, channel: int, harmonics: dict[int, tuple[float, float]]
    ) -> None:
        self._unsupported("set_harmonics")

    def set_channel_combine(self, channel: int, source_channel: int | None) -> None:
        self._unsupported("set_channel_combine")

    def set_channel_skew(self, channel: int, seconds: float) -> None:
        self._unsupported("set_channel_skew")

    def set_output_topology(self, channel: int, topology: str) -> None:
        self._unsupported("set_output_topology")

    def set_trigger_delay(self, channel: int, seconds: float) -> None:
        self._unsupported("set_trigger_delay")

    def configure_iq(
        self, channel: int, i_waveform: str, q_waveform: str, sample_rate: float
    ) -> None:
        self._unsupported("configure_iq")

    def configure_sequence(self, name: str, steps: tuple[SequenceStep, ...]) -> None:
        self._unsupported("configure_sequence")

    def arm(self, channel: int | None = None) -> None:
        self._unsupported("arm")

    def run(self, channel: int | None = None) -> None:
        self._unsupported("run")

    def stop(self, channel: int | None = None) -> None:
        self._unsupported("stop")

    def list_arbitrary(self) -> tuple[str, ...]:
        self._unsupported("list_arbitrary")

    def delete_arbitrary(self, name: str) -> None:
        self._unsupported("delete_arbitrary")

    def set_multitone(
        self, channel: int, tones: tuple[tuple[float, float, float], ...]
    ) -> None:
        self._unsupported("set_multitone")

    def set_digital_pattern(
        self, channel: int, pattern: bytes, bit_rate: float, logic_standard: str
    ) -> None:
        self._unsupported("set_digital_pattern")

    def get_extension(self, name: str) -> object:
        self._unsupported(name)

    def measure_frequency(self) -> float:
        self._unsupported("measure_frequency")

    def _analog_modulation(
        self,
        channel: int,
        mode: str,
        source: str,
        shape: str,
        frequency_hz: float | None,
        setting: str,
    ) -> None:
        source_code = _choice(source, {"internal": "INT", "external": "EXT"})
        commands = [f"MOD{mode}SRC {source_code}", setting]
        if source_code == "INT":
            shapes = {
                "sine": "SINE",
                "square": "SQUARE",
                "triangle": "TRIANG",
                "ramp_up": "RAMPUP",
                "ramp_down": "RAMPDN",
                "noise": "NOISE",
                "dc": "DC",
                "sinc": "SINC",
                "exponential_rise": "EXPRISE",
                "logarithmic_rise": "LOGRISE",
            }
            shapes.update({f"arb{slot}": f"ARB{slot}" for slot in range(1, 5)})
            shapes.update(
                {f"prbs{order}": f"PRBSPN{order}" for order in (7, 9, 11, 15, 20, 23)}
            )
            commands.append(f"MOD{mode}SHAPE {_choice(shape, shapes)}")
            if frequency_hz is not None:
                commands.append(f"MOD{mode}FREQ {_number(frequency_hz)}")
        self._write(channel, *commands)

    @staticmethod
    def _arb_slot(slot: int) -> str:
        if slot not in (1, 2, 3, 4):
            raise ValueError("Expected arbitrary waveform slot 1 to 4.")
        return f"ARB{slot}"


_ADAPTERS: list[type[BrandAdapter]] = []


class BrandAdapter(BaseAdapter):
    brand = ""
    vendor_aliases: tuple[str, ...] = ()
    MODEL_PATTERNS = ()

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        _ADAPTERS.append(cls)

    @classmethod
    def matches(cls, vendor: str, model: str) -> bool:
        return any(
            alias and alias.upper() in vendor
            for alias in (cls.brand, *cls.vendor_aliases)
        ) and (
            not cls.MODEL_PATTERNS
            or any(pattern.search(model) for pattern in cls.MODEL_PATTERNS)
        )
