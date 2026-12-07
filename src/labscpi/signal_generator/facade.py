"""Public signal generator facade."""

from __future__ import annotations

import logging
import time

try:
    import pyvisa
except ImportError:
    pyvisa = None

from . import pick_adapter
from .base import (
    AmplitudeUnit,
    BaseAdapter,
    ChannelError,
    Load,
    NotConnectedError,
    NotSupportedError,
    SequenceStep,
    SignalGeneratorError,
    Waveform,
    _Session,
    require_connected,
)


class SignalGenerator:
    """Brand-agnostic signal generator controller using PyVISA."""

    def __init__(
        self,
        visa_address: str,
        *,
        timeout_ms: int = 3000,
        check_errors: bool = True,
        wait_opc: bool = True,
        logger: logging.Logger | None = None,
        rm: pyvisa.ResourceManager | None = None,
        defer_init_io: bool = True,
    ) -> None:
        self.address = visa_address
        self.timeout_ms = int(timeout_ms)
        self.check_errors = check_errors
        self.wait_opc = wait_opc
        self.logger = logger or logging.getLogger(__name__ + ".siggen")
        self.rm = rm
        self._defer_init_io = defer_init_io

        self._resource = None
        self._session: _Session | None = None
        self._adapter: BaseAdapter | None = None
        self._connected = False
        self.identity: str | None = None

    # ----- lifecycle -----
    def connect(self) -> None:
        if self._connected:
            return
        if self.rm is None:
            if pyvisa is None:
                raise ImportError(
                    "pyvisa is not installed. Please 'pip install pyvisa'."
                )
            self.rm = pyvisa.ResourceManager()
        self._resource = self.rm.open_resource(self.address)
        try:
            self._resource.write_termination = "\n"
            self._resource.read_termination = "\r\n"
            self._resource.timeout = self.timeout_ms
            self._session = _Session(
                resource=self._resource,
                check_errors=self.check_errors,
                wait_opc=self.wait_opc,
                logger=self.logger,
            )
            self._connected = True
            if not self._defer_init_io:
                self.initialize()
        except BaseException:
            try:
                self.close()
            except Exception:
                self.logger.debug(
                    "Could not close the failed connection", exc_info=True
                )
            raise

    def initialize(self) -> None:
        if self._session is None:
            raise NotConnectedError("Not connected; call connect() first.")
        if self._adapter is not None:
            return
        self.identity = self._session.query("*IDN?").strip()
        Adapter = pick_adapter(self.identity)
        if Adapter is BaseAdapter:
            self.logger.warning(
                "Unrecognized signal generator %r. Using the generic adapter.",
                self.identity,
            )
        adapter = Adapter(self._session, self.identity)
        adapter.startup()
        self._adapter = adapter

    def close(self) -> None:
        if self._resource is None:
            return
        try:
            if self._adapter is not None:
                try:
                    self._adapter.shutdown()
                except Exception:
                    self.logger.debug("Adapter shutdown failed", exc_info=True)
            self._resource.close()
        finally:
            self._resource = None
            self._session = None
            self._adapter = None
            self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def _dev(self) -> BaseAdapter:
        if self._adapter is None:
            raise NotConnectedError("Call connect() and initialize() first.")
        return self._adapter

    @require_connected
    def set_timeout(self, timeout_ms: int) -> None:
        self.timeout_ms = int(timeout_ms)
        self._resource.timeout = self.timeout_ms

    @require_connected
    def write_raw(self, cmd: str) -> None:
        self._session.write(cmd)

    @require_connected
    def query_raw(self, cmd: str) -> str:
        return self._session.query(cmd)

    def set_waveform(self, channel: int, waveform: Waveform | str) -> None:
        self._dev.set_waveform(channel, waveform)

    def set_frequency(
        self, channel: int, hz: float, *, waveform: Waveform | str = Waveform.SINE
    ) -> None:
        self._dev.set_frequency(channel, hz, waveform=waveform)

    def set_period(
        self, channel: int, seconds: float, *, waveform: Waveform | str = Waveform.SINE
    ) -> None:
        self._dev.set_period(channel, seconds, waveform=waveform)

    def set_amplitude(
        self, channel: int, value: float, unit: AmplitudeUnit | str = AmplitudeUnit.VPP
    ) -> None:
        self._dev.set_amplitude(channel, value, unit)

    def set_expected_load(self, channel: int, load: float | Load) -> None:
        self._dev.set_expected_load(channel, load)

    def set_offset(self, channel: int, volts: float) -> None:
        self._dev.set_offset(channel, volts)

    def set_high_level(self, channel: int, volts: float) -> None:
        self._dev.set_high_level(channel, volts)

    def set_low_level(self, channel: int, volts: float) -> None:
        self._dev.set_low_level(channel, volts)

    def set_phase(self, channel: int, degrees: float) -> None:
        self._dev.set_phase(channel, degrees)

    def set_square_duty_cycle(self, channel: int, percent: float) -> None:
        self._dev.set_square_duty_cycle(channel, percent)

    def set_ramp_symmetry(self, channel: int, percent: float) -> None:
        self._dev.set_ramp_symmetry(channel, percent)

    def set_pulse_width(self, channel: int, seconds: float) -> None:
        self._dev.set_pulse_width(channel, seconds)

    def set_pulse_duty_cycle(self, channel: int, percent: float) -> None:
        self._dev.set_pulse_duty_cycle(channel, percent)

    def set_pulse_delay(self, channel: int, seconds: float) -> None:
        self._dev.set_pulse_delay(channel, seconds)

    def set_pulse_rise_time(self, channel: int, seconds: float) -> None:
        self._dev.set_pulse_rise_time(channel, seconds)

    def set_pulse_fall_time(self, channel: int, seconds: float) -> None:
        self._dev.set_pulse_fall_time(channel, seconds)

    def set_prbs_bit_rate(self, channel: int, bits_per_second: float) -> None:
        self._dev.set_prbs_bit_rate(channel, bits_per_second)

    def set_prbs_edge_time(self, channel: int, seconds: float) -> None:
        self._dev.set_prbs_edge_time(channel, seconds)

    def set_trigger_period(self, channel: int, seconds: float) -> None:
        self._dev.set_trigger_period(channel, seconds)

    def set_arb_dc_offset(self, channel: int, volts: float) -> None:
        self._dev.set_arb_dc_offset(channel, volts)

    def output(self, channel: int, on: bool) -> None:
        self._dev.output(channel, on)

    def safe_off(self, channel: int) -> None:
        """Switch off this channel's main output after consuming any pending SCPI event."""
        adapter = self._dev
        adapter.check_channel(channel)
        try:
            # An earlier failure can leave an event before the checked channel selection.
            adapter.s.query("*ESR?")
        finally:
            adapter.safe_off(channel)

    def safe_off_all(self) -> None:
        """Every channel of the model switched off (:meth:`safe_off`), each one tried even when
        another fails; then a SignalGeneratorError naming the channels that could not be. The
        channels are its adapter's ``channel_count``; a model it does not list: 1 and 2, a
        channel the adapter refuses as absent (ChannelError) ending them."""
        adapter = self._dev
        listed = adapter.channels_listed
        failed = []
        for channel in range(1, (adapter.channel_count if listed else 2) + 1):
            try:
                self.safe_off(channel)
            except Exception as exc:
                if not listed and isinstance(exc, ChannelError):
                    break  # the model has no such channel: the last was its last
                failed.append((channel, exc))
        if failed:
            channels = ", ".join(str(channel) for channel, _exc in failed)
            why = "; ".join(f"channel {channel}: {exc}" for channel, exc in failed)
            raise SignalGeneratorError(f"Channel {channels} could not be switched off ({why})")

    def set_sweep_enabled(self, channel: int, on: bool) -> None:
        self._dev.set_sweep_enabled(channel, on)

    def set_noise_enabled(self, channel: int, on: bool) -> None:
        self._dev.set_noise_enabled(channel, on)

    def set_sync_enabled(self, channel: int, on: bool) -> None:
        self._dev.set_sync_enabled(channel, on)

    def set_output_polarity(self, channel: int, mode: str) -> None:
        self._dev.set_output_polarity(channel, mode)

    def set_amplitude_range(self, channel: int, mode: str) -> None:
        self._dev.set_amplitude_range(channel, mode)

    def set_trigger_source(self, channel: int, mode: str) -> None:
        self._dev.set_trigger_source(channel, mode)

    def set_trigger_edge(self, channel: int, mode: str) -> None:
        self._dev.set_trigger_edge(channel, mode)

    def set_sync_source(self, channel: int, mode: str) -> None:
        self._dev.set_sync_source(channel, mode)

    def set_trigger_output(self, channel: int, mode: str) -> None:
        self._dev.set_trigger_output(channel, mode)

    def set_burst_mode(self, channel: int, mode: str) -> None:
        self._dev.set_burst_mode(channel, mode)

    def set_modulation(self, channel: int, mode: str) -> None:
        self._dev.set_modulation(channel, mode)

    def set_prbs_pattern(self, channel: int, polynomial: int) -> None:
        self._dev.set_prbs_pattern(channel, polynomial)

    def set_noise_levels(
        self, channel: int, noise_percent: int, waveform_percent: int
    ) -> None:
        self._dev.set_noise_levels(channel, noise_percent, waveform_percent)

    def set_pulse_edge_range(self, channel: int, range_index: int) -> None:
        self._dev.set_pulse_edge_range(channel, range_index)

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
        self._dev.configure_sweep(
            channel,
            start_hz,
            stop_hz,
            seconds,
            spacing=spacing,
            direction=direction,
            triggered=triggered,
            marker_hz=marker_hz,
        )

    def configure_burst(
        self,
        channel: int,
        *,
        count: int | None = None,
        phase_degrees: float | None = None,
    ) -> None:
        self._dev.configure_burst(channel, count=count, phase_degrees=phase_degrees)

    def configure_am(
        self,
        channel: int,
        depth_percent: float,
        *,
        source: str = "internal",
        shape: str = "sine",
        frequency_hz: float | None = None,
    ) -> None:
        self._dev.configure_am(
            channel,
            depth_percent,
            source=source,
            shape=shape,
            frequency_hz=frequency_hz,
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
        self._dev.configure_fm(
            channel, deviation_hz, source=source, shape=shape, frequency_hz=frequency_hz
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
        self._dev.configure_pm(
            channel,
            deviation_degrees,
            source=source,
            shape=shape,
            frequency_hz=frequency_hz,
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
        self._dev.configure_sum(
            channel,
            level_percent,
            source=source,
            shape=shape,
            frequency_hz=frequency_hz,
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
        self._dev.configure_pwm(
            channel,
            width_seconds=width_seconds,
            duty_percent=duty_percent,
            source=source,
            shape=shape,
            frequency_hz=frequency_hz,
        )

    def configure_fsk(
        self,
        channel: int,
        hop_hz: float,
        *,
        source: str = "internal",
        rate_hz: float | None = None,
        edge: str = "rising",
    ) -> None:
        self._dev.configure_fsk(
            channel, hop_hz, source=source, rate_hz=rate_hz, edge=edge
        )

    def configure_bpsk(
        self,
        channel: int,
        phase_degrees: float,
        *,
        source: str = "internal",
        rate_hz: float | None = None,
        edge: str = "rising",
    ) -> None:
        self._dev.configure_bpsk(
            channel, phase_degrees, source=source, rate_hz=rate_hz, edge=edge
        )

    def trigger(self) -> None:
        self._dev.trigger()

    def align_phase(self) -> None:
        self._dev.align_phase()

    def reset(self) -> None:
        self._dev.reset()

    def set_tracking(self, mode: str) -> None:
        self._dev.set_tracking(mode)

    def set_reference_clock(self, source: str) -> None:
        self._dev.set_reference_clock(source)

    def set_sync_role(self, role: str) -> None:
        self._dev.set_sync_role(role)

    def get_reference_clock(self) -> str:
        return self._dev.get_reference_clock()

    def set_output_coupling(self, on: bool) -> None:
        self._dev.set_output_coupling(on)

    def set_amplitude_coupling(self, on: bool) -> None:
        self._dev.set_amplitude_coupling(on)

    def set_frequency_coupling(
        self,
        on: bool,
        *,
        ratio: float | None = None,
        offset_hz: float | None = None,
        pulse: bool = False,
    ) -> None:
        self._dev.set_frequency_coupling(
            on, ratio=ratio, offset_hz=offset_hz, pulse=pulse
        )

    def save_setup(self, slot: int) -> None:
        self._dev.save_setup(slot)

    def recall_setup(self, slot: int) -> None:
        self._dev.recall_setup(slot)

    def capture_setup(self) -> bytes:
        return self._dev.capture_setup()

    def restore_setup(self, data: bytes) -> None:
        self._dev.restore_setup(data)

    def is_operation_complete(self) -> bool:
        return self._dev.is_operation_complete()

    def select_arbitrary(self, channel: int, name: str) -> None:
        self._dev.select_arbitrary(channel, name)

    def get_arbitrary_info(self, slot: int) -> str:
        return self._dev.get_arbitrary_info(slot)

    def download_arbitrary(self, slot: int) -> bytes:
        return self._dev.download_arbitrary(slot)

    def upload_arbitrary(self, slot: int, data: bytes) -> None:
        self._dev.upload_arbitrary(slot, data)

    def resize_arbitrary(self, slot: int, sample_count: int) -> None:
        self._dev.resize_arbitrary(slot, sample_count)

    def define_arbitrary(
        self, slot: int, name: str, *, interpolate: bool = True
    ) -> None:
        self._dev.define_arbitrary(slot, name, interpolate=interpolate)

    def get_waveform(self, channel: int) -> Waveform:
        return self._dev.get_waveform(channel)

    def get_frequency(self, channel: int) -> float:
        return self._dev.get_frequency(channel)

    def get_amplitude(
        self, channel: int, unit: AmplitudeUnit | str = AmplitudeUnit.VPP
    ) -> float:
        return self._dev.get_amplitude(channel, unit)

    def get_offset(self, channel: int) -> float:
        return self._dev.get_offset(channel)

    def get_expected_load(self, channel: int) -> float | Load:
        return self._dev.get_expected_load(channel)

    def is_output_on(self, channel: int) -> bool:
        return self._dev.is_output_on(channel)

    def set_output_limits(
        self, channel: int, low_volts: float, high_volts: float
    ) -> None:
        self._dev.set_output_limits(channel, low_volts, high_volts)

    def set_sample_rate(self, channel: int, samples_per_second: float) -> None:
        self._dev.set_sample_rate(channel, samples_per_second)

    def set_noise_bandwidth(self, channel: int, hz: float) -> None:
        self._dev.set_noise_bandwidth(channel, hz)

    def set_harmonics(
        self, channel: int, harmonics: dict[int, tuple[float, float]]
    ) -> None:
        self._dev.set_harmonics(channel, harmonics)

    def set_channel_combine(self, channel: int, source_channel: int | None) -> None:
        self._dev.set_channel_combine(channel, source_channel)

    def set_channel_skew(self, channel: int, seconds: float) -> None:
        self._dev.set_channel_skew(channel, seconds)

    def set_output_topology(self, channel: int, topology: str) -> None:
        self._dev.set_output_topology(channel, topology)

    def set_trigger_delay(self, channel: int, seconds: float) -> None:
        self._dev.set_trigger_delay(channel, seconds)

    def configure_iq(
        self, channel: int, i_waveform: str, q_waveform: str, sample_rate: float
    ) -> None:
        self._dev.configure_iq(channel, i_waveform, q_waveform, sample_rate)

    def configure_sequence(self, name: str, steps: tuple[SequenceStep, ...]) -> None:
        self._dev.configure_sequence(name, steps)

    def arm(self, channel: int | None = None) -> None:
        self._dev.arm(channel)

    def run(self, channel: int | None = None) -> None:
        self._dev.run(channel)

    def stop(self, channel: int | None = None) -> None:
        self._dev.stop(channel)

    def list_arbitrary(self) -> tuple[str, ...]:
        return self._dev.list_arbitrary()

    def delete_arbitrary(self, name: str) -> None:
        self._dev.delete_arbitrary(name)

    def set_multitone(
        self, channel: int, tones: tuple[tuple[float, float, float], ...]
    ) -> None:
        self._dev.set_multitone(channel, tones)

    def set_digital_pattern(
        self, channel: int, pattern: bytes, bit_rate: float, logic_standard: str
    ) -> None:
        self._dev.set_digital_pattern(channel, pattern, bit_rate, logic_standard)

    def get_extension(self, name: str) -> object:
        return self._dev.get_extension(name)

    def measure_frequency(self) -> float:
        return self._dev.measure_frequency()

    def selftest_interface(self, channels: tuple[int, ...] = (1,)) -> dict:
        """Exercise the interface with the outputs disconnected from the DUT."""
        adapter = self._dev
        out = {
            "identity": self.identity,
            "adapter": type(adapter).__name__,
            "calls": {},
            "features": {},
        }

        transport_failed = False

        def _call(name, fn, *args, **kwargs):
            nonlocal transport_failed
            if transport_failed and not name.endswith(".output_off_unchecked"):
                return None
            self.logger.info("selftest >> %s", name)
            start = time.monotonic()
            try:
                result = fn(*args, **kwargs)
            except NotSupportedError as error:
                self.logger.info(
                    "selftest    SKIP (%.0f ms) %s: %s",
                    (time.monotonic() - start) * 1000,
                    name,
                    error,
                )
                out["calls"][name] = {
                    "ok": False,
                    "error": "NotSupported",
                    "msg": str(error),
                }
                out["features"][name] = False
            except Exception as error:  # noqa: BLE001
                transport_error = isinstance(error, OSError) or (
                    pyvisa is not None and isinstance(error, pyvisa.errors.VisaIOError)
                )
                transport_failed = transport_failed or transport_error
                self.logger.info(
                    "selftest    FAIL (%.0f ms) %s: %s",
                    (time.monotonic() - start) * 1000,
                    name,
                    error,
                )
                out["calls"][name] = {
                    "ok": False,
                    "error": type(error).__name__,
                    "msg": str(error),
                }
                if transport_error:
                    out["calls"][name]["transport_error"] = True
            else:
                self.logger.info(
                    "selftest    OK   (%.0f ms) %s",
                    (time.monotonic() - start) * 1000,
                    name,
                )
                out["calls"][name] = {"ok": True}
                return result
            return None

        _call("query_raw_idn", self.query_raw, "*IDN?")
        _call("get_reference_clock", self.get_reference_clock)
        _call("is_operation_complete", self.is_operation_complete)
        if adapter.channel_count > 1:
            _call("set_tracking_off", self.set_tracking, "off")
            _call("set_output_coupling_off", self.set_output_coupling, False)
            _call("set_amplitude_coupling_off", self.set_amplitude_coupling, False)
            _call("set_frequency_coupling_off", self.set_frequency_coupling, False)
            _call(
                "set_pulse_frequency_coupling_off",
                self.set_frequency_coupling,
                False,
                pulse=True,
            )

        channels = channels or (1,)
        for channel in channels:
            if transport_failed:
                break
            if not self._selftest_channel(channel, _call, out["calls"]):
                return out

        if adapter.channel_count > 1:
            _call("align_phase", self.align_phase)
            if set(channels) == set(range(1, adapter.channel_count + 1)):
                _call("set_tracking_equal", self.set_tracking, "equal")
                _call("set_tracking_off_final", self.set_tracking, "off")
        _call("get_arbitrary_info", self.get_arbitrary_info, 1)
        _call("download_arbitrary", self.download_arbitrary, 1)
        _call("capture_setup", self.capture_setup)
        return out

    def _selftest_channel(self, channel, call, calls) -> bool:
        def _call(name, fn, *args, **kwargs):
            return call(f"ch{channel}.{name}", fn, channel, *args, **kwargs)

        def _ok(name):
            return calls.get(f"ch{channel}.{name}", {}).get("ok", False)

        try:
            _call("output_off_initial", self.output, False)
            if not _ok("output_off_initial"):
                return False
            _call("set_sweep_disabled", self.set_sweep_enabled, False)
            _call("set_burst_off", self.set_burst_mode, "off")
            _call("set_modulation_off", self.set_modulation, "off")
            _call("set_waveform_sine", self.set_waveform, Waveform.SINE)
            _call("set_expected_load", self.set_expected_load, Load.HIGH_Z)
            _call("set_frequency", self.set_frequency, 1_000)
            _call("set_period", self.set_period, 0.001)
            _call("set_amplitude", self.set_amplitude, 0.1)
            _call("set_offset", self.set_offset, 0)
            _call("set_phase", self.set_phase, 0)
            _call("set_output_polarity", self.set_output_polarity, "normal")
            core = (
                "set_sweep_disabled",
                "set_burst_off",
                "set_modulation_off",
                "set_expected_load",
                "set_waveform_sine",
                "set_frequency",
                "set_amplitude",
                "set_offset",
            )
            if all(_ok(name) for name in core):
                _call("output_on", self.output, True)
            else:
                calls[f"ch{channel}.output_on"] = {
                    "ok": False,
                    "error": "PrerequisiteFailed",
                }
        finally:
            _call("output_off", self.output, False)
            shutdown = calls.get(f"ch{channel}.output_off")
            if shutdown is None or shutdown.get("transport_error"):
                _call("output_off_unchecked", self._selftest_output_off)
                if _ok("output_off_unchecked"):
                    calls[f"ch{channel}.output_off_unchecked"]["confirmed"] = False
        if not _ok("output_off"):
            return False

        _call("set_waveform_square", self.set_waveform, Waveform.SQUARE)
        _call("set_square_duty_cycle", self.set_square_duty_cycle, 40)
        _call("set_waveform_ramp", self.set_waveform, Waveform.RAMP)
        _call("set_ramp_symmetry", self.set_ramp_symmetry, 40)
        _call("set_waveform_pulse", self.set_waveform, Waveform.PULSE)
        _call("set_pulse_frequency", self.set_frequency, 1_000, waveform=Waveform.PULSE)
        _call("set_pulse_width", self.set_pulse_width, 0.0002)
        _call("set_pulse_duty_cycle", self.set_pulse_duty_cycle, 25)
        _call("set_pulse_edge_range", self.set_pulse_edge_range, 1)
        _call("set_pulse_rise_time", self.set_pulse_rise_time, 20e-9)
        _call("set_pulse_fall_time", self.set_pulse_fall_time, 25e-9)
        _call("set_pulse_delay", self.set_pulse_delay, 1e-6)
        _call("set_prbs_pattern", self.set_prbs_pattern, 7)
        _call("set_prbs_bit_rate", self.set_prbs_bit_rate, 1_000)
        _call("set_prbs_edge_time", self.set_prbs_edge_time, 20e-9)
        _call("set_waveform_noise", self.set_waveform, Waveform.NOISE)
        _call("set_waveform_sine_final", self.set_waveform, Waveform.SINE)
        _call("set_noise_levels", self.set_noise_levels, 10, 90)
        _call("enable_noise", self.set_noise_enabled, True)
        _call("disable_noise", self.set_noise_enabled, False)
        _call("set_trigger_source_internal", self.set_trigger_source, "internal")
        _call("set_trigger_edge", self.set_trigger_edge, "rising")
        _call("set_trigger_period", self.set_trigger_period, 0.01)
        _call("set_trigger_source_manual", self.set_trigger_source, "manual")
        _call("set_trigger_output", self.set_trigger_output, "auto")
        _call("set_sync_source", self.set_sync_source, "carrier")
        _call("configure_sweep", self.configure_sweep, 900, 1_100, 0.1, triggered=True)
        _call("enable_sweep", self.set_sweep_enabled, True)
        call(f"ch{channel}.trigger_sweep", self.trigger)
        _call("disable_sweep", self.set_sweep_enabled, False)
        _call("configure_burst", self.configure_burst, count=3, phase_degrees=0)
        _call("enable_burst", self.set_burst_mode, "cycles")
        call(f"ch{channel}.trigger_burst", self.trigger)
        _call("disable_burst", self.set_burst_mode, "off")
        _call("configure_am", self.configure_am, 20, frequency_hz=100)
        _call("enable_am", self.set_modulation, "am")
        _call("disable_am", self.set_modulation, "off")
        _call("configure_fm", self.configure_fm, 100, frequency_hz=100)
        _call("configure_pm", self.configure_pm, 20, frequency_hz=100)
        _call("configure_fsk", self.configure_fsk, 1_100, rate_hz=100)
        _call("configure_bpsk", self.configure_bpsk, 90, rate_hz=100)
        _call("configure_sum", self.configure_sum, 20, frequency_hz=100)
        _call("is_output_on", self.is_output_on)
        return True

    def _selftest_output_off(self, channel: int) -> None:
        session = self._session
        check_errors, wait_opc = session.check_errors, session.wait_opc
        session.check_errors = session.wait_opc = False
        try:
            self.output(channel, False)
        finally:
            session.check_errors, session.wait_opc = check_errors, wait_opc
