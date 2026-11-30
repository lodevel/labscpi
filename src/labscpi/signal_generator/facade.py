"""Public signal generator facade."""

from __future__ import annotations

import logging

try:
    import pyvisa
except ImportError:
    pyvisa = None

from . import pick_adapter
from .base import (
    AmplitudeUnit,
    BaseAdapter,
    Load,
    NotConnectedError,
    SequenceStep,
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
