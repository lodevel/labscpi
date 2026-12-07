---
doc_id: scpi-signal-generator-api-contract-v2
title: SCPI Signal Generator — Driver API Contract
type: api_contract
domain: bijective_procedures
language: en
version: "2.1.0"
status: current
audience: [user, codegen, test, llm]
package: labscpi
class_name: SignalGenerator
facade_module: labscpi.signal_generator
transports: [ASRL, TCPIP, GPIB]
default_timeout_ms: 3000
description: "Specifies the public SignalGenerator API, VISA lifecycle, waveform and output operations, generation modes, timing, setup storage, and errors."
---

# SCPI Signal Generator — Driver API Contract

This document specifies the public API of the `SignalGenerator` class shipped
by `labscpi`. Procedure authors and equipment-pack tooling use it to map
operation arguments to Python calls. A model adapter supplies the commands
behind that interface.

---

## 1. Module location and imports

### 1.1 Class location

```python
from labscpi import SignalGenerator
from labscpi.signal_generator import AmplitudeUnit, Load, SequenceStep, Waveform
```

### 1.2 Internal module structure

`facade.py` holds the public class, `base.py` holds the session and generic
adapter, and each brand has its own module. The package discovers those modules
and selects the adapter from the vendor and model in `*IDN?`.

### 1.3 Stability promise

The public method names and signatures form the v2 contract. The adapter
selects commands and determines which operations and readbacks are available.

---

## 2. Class API summary

| Group | Operations |
|---|---|
| Lifecycle | `connect`, `initialize`, `safe_off`, `safe_off_all`, `close`, `reset` |
| Output | `output`, levels, load, polarity, limits |
| Waveform | Shape, frequency, period, phase, pulse, noise and PRBS settings |
| Generation modes | Sweep, burst and modulation |
| Synchronization | Trigger, sync, reference clock, tracking and coupling |
| Waveform memory | Select, define, resize, upload and download |
| Advanced modes | Sequences, IQ and model-dependent waveform controls |
| Instrument state | Setup slots, binary setup snapshots and operation completion |
| Diagnostics | `selftest_interface` |

## 3. Constructor

### 3.1 Signature

```python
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
) -> None: ...
```

### 3.2 Parameters

| Parameter | Meaning |
|---|---|
| `visa_address` | VISA resource string. The bench TG5012A uses `ASRL8::INSTR`. |
| `timeout_ms` | VISA timeout per call, in milliseconds. |
| `check_errors` | Check command, execution and query status after writes. |
| `wait_opc` | Query `*OPC?` after writes. |
| `logger`, `rm` | Optional Python logger and shared VISA resource manager. |
| `defer_init_io` | When true, the caller invokes `initialize()` after opening. |

### 3.3 Constructor side effects

Construction only records settings. `connect()` opens the VISA resource.

## 4. Lifecycle

### 4.1 `connect()`

Opens the resource and sets the timeout and line terminators. Calling it on an
open instance is a no-op. The `is_connected` property reports whether the
VISA session is open. With `defer_init_io=False` it also initializes.

### 4.2 `initialize()`

Reads `*IDN?`, selects an adapter and calls its startup hook. The TG5012A inherits
the generic commands. Unrecognized identities use the one-channel generic
adapter and log a warning. Calling it on an initialized instance is a no-op.

### 4.3 `close()`

Calls the adapter shutdown hook, closes the VISA resource, and clears the
connection state. Calling it again is a no-op. The caller controls output
state explicitly. The shared resource manager stays open.

### 4.4 `safe_off(channel)`

Attempts to drain a pending SCPI event before selecting the channel, then
sends the main output OFF. The OFF command is attempted even if the status
query fails. The driver checks the channel selection and the OFF command even
when routine error checks are disabled. Direct output readback depends on the adapter.

The caller supplies the outputs to switch off. Tracking, coupling, recalled
setups and raw SCPI can affect other channels. Plan the output list for the
actual configuration, and control SYNC OUT explicitly when using it.

### 4.4a `safe_off_all()`

`safe_off` on every channel of the model (its adapter's `channel_count`; a
model no adapter lists: channels 1 and 2, a `ChannelError` ending them), each
one tried even when another fails, then a `SignalGeneratorError` naming the
channels that could not be switched off. The pack's switch-off at a code
test's end (`safe_off.all`) calls it: a code test cannot say which channels
its phases used.

### 4.5 Call pattern

```python
generator = SignalGenerator("ASRL8::INSTR")
try:
    generator.connect()
    generator.initialize()
    generator.set_waveform(1, Waveform.SINE)
    generator.set_expected_load(1, Load.HIGH_Z)
    generator.set_frequency(1, 1_000)
    generator.set_amplitude(1, 1.0)
finally:
    generator.close()
```

## 5. Per-method specifications

Channels and slots are 1-based. The TG5012A has two output channels. Setters
return `None`. The generator enforces physical limits for the current waveform
and operating mode. A set operation can adjust related instrument settings.

### 5.1 Waveform and output

| Enum | Values | TG5012A support |
|---|---|---|
| `Waveform` | `sine`, `square`, `triangle`, `ramp`, `pulse`, `noise`, `prbs`, `arbitrary`, `dc`, `multitone` | All except `multitone`. Selecting `prbs` selects PN7. |
| `AmplitudeUnit` | `VPP`, `VRMS`, `DBM` | All three, subject to the selected waveform and expected load. |
| `Load` | `Load.HIGH_Z` (`high_z`) | High impedance. A numeric load in ohms is a separate input. |

| Method | Behavior |
|---|---|
| `set_waveform(channel, waveform)` | Select a `Waveform` or its string value. |
| `set_frequency(channel, hz, *, waveform=Waveform.SINE)`, `set_period(channel, seconds, *, waveform=Waveform.SINE)` | Set carrier timing. Pass `Waveform.PULSE` for pulse timing. |
| `set_amplitude(channel, value, unit=AmplitudeUnit.VPP)` | Set amplitude in Vpp, Vrms or dBm. |
| `set_offset(channel, volts)`, `set_high_level(channel, volts)`, `set_low_level(channel, volts)` | Set DC offset or absolute levels. |
| `set_expected_load(channel, load)` | Set the assumed load in ohms or use `Load.HIGH_Z`. The TG5012A accepts 1–10,000 Ω or high impedance. |
| `set_amplitude_range(channel, mode)` | Select `auto` or `hold`. |
| `set_output_polarity(channel, mode)`, `output(channel, on)` | Set `normal` or `inverted` polarity and enable or disable the main output. |
| `set_phase(channel, degrees)`, `set_square_duty_cycle(channel, percent)`, `set_ramp_symmetry(channel, percent)` | Set phase or waveform symmetry. |
| `set_pulse_width`, `set_pulse_delay`, `set_pulse_rise_time`, `set_pulse_fall_time` | Each takes `(channel, seconds)`. |
| `set_pulse_duty_cycle(channel, percent)`, `set_pulse_edge_range(channel, range_index)` | Set pulse duty cycle and the edge-time range. The TG5012A accepts indices `1`, `2`, and `3`. |
| `set_prbs_pattern(channel, polynomial)`, `set_prbs_bit_rate(channel, bits_per_second)`, `set_prbs_edge_time(channel, seconds)` | Set PRBS pattern and timing. The TG5012A accepts polynomial orders `7`, `9`, `11`, `15`, `20`, and `23`. |
| `set_noise_enabled(channel, on)`, `set_noise_levels(channel, noise_percent, waveform_percent)` | Add noise to the carrier and set both levels. |

### 5.2 Sweep, burst and modulation

| Method | Behavior |
|---|---|
| `configure_sweep(channel, start_hz, stop_hz, seconds, *, spacing="linear", direction="up", triggered=False, marker_hz=None)` | Set sweep frequencies, duration, marker and mode. Spacing is `linear` or `logarithmic`. Direction is `up`, `down`, `up_down` or `down_up`. |
| `set_sweep_enabled(channel, on)` | Enable or disable sweep. |
| `configure_burst(channel, *, count=None, phase_degrees=None)` | Set burst count and start phase. |
| `set_burst_mode(channel, mode)` | Select `off`, `cycles`, `gated` or `infinite`. |
| `configure_am(channel, depth_percent, *, source="internal", shape="sine", frequency_hz=None)` | Set AM depth (%). |
| `configure_fm(channel, deviation_hz, *, source="internal", shape="sine", frequency_hz=None)` | Set FM deviation (Hz). |
| `configure_pm(channel, deviation_degrees, *, source="internal", shape="sine", frequency_hz=None)` | Set PM deviation (degrees). |
| `configure_sum(channel, level_percent, *, source="internal", shape="sine", frequency_hz=None)` | Set SUM level (%). |
| `configure_pwm(channel, *, width_seconds=None, duty_percent=None, source="internal", shape="sine", frequency_hz=None)` | Supply exactly one of `width_seconds` and `duty_percent`. |
| `configure_fsk(channel, hop_hz, *, source="internal", rate_hz=None, edge="rising")` | Set FSK hop frequency (Hz). External edges are `rising` and `falling`. |
| `configure_bpsk(channel, phase_degrees, *, source="internal", rate_hz=None, edge="rising")` | Set BPSK phase (degrees). External edges are `rising` and `falling`. |
| `set_modulation(channel, mode)` | Select `off`, `am`, `fm`, `pm`, `pwm`, `sum`, `fsk` or `bpsk`. |

Modulation sources are `internal` and `external`. For internal AM, FM, PM,
PWM, and SUM, the TG5012A accepts these shapes:

- `sine`, `square`, `triangle`, `ramp_up`, `ramp_down`, `noise`, `dc`, `sinc`,
  `exponential_rise`, `logarithmic_rise`
- `arb1`, `arb2`, `arb3`, `arb4`
- `prbs7`, `prbs9`, `prbs11`, `prbs15`, `prbs20`, `prbs23`

For these modes, shape and frequency apply only to the internal source.
`configure_sweep` and `configure_burst` set parameters. Use
`set_sweep_enabled`, `set_burst_mode`, or `set_modulation` to activate the mode.

### 5.3 Trigger, sync and channel relationships

| Method | Behavior |
|---|---|
| `set_trigger_source(channel, mode)` | Select `internal`, `external`, `other_channel` or `manual`. |
| `set_trigger_period(channel, seconds)`, `set_trigger_edge(channel, mode)` | Set the period for internal triggering or the `rising`/`falling` edge. |
| `trigger()` | Send the software trigger. |
| `set_sync_enabled(channel, on)`, `set_sync_source(channel, mode)`, `set_trigger_output(channel, mode)` | Control the sync connector and cross-channel trigger signal. Sources include `auto`, `carrier`, `modulation`, `sweep`, `burst` and `trigger`. Trigger output also accepts `off`. |
| `set_reference_clock(source)`, `get_reference_clock()` | Set or query `internal` or `external` reference. |
| `set_sync_role(role)`, `align_phase()` | Set `independent`, `master` or `slave` role and align channel phases. |
| `set_tracking(mode)` | Select `off`, `equal` or `inverted` tracking. |
| `set_output_coupling(on)`, `set_amplitude_coupling(on)` | Couple output toggling or amplitude. |
| `set_frequency_coupling(on, *, ratio=None, offset_hz=None, pulse=False)` | Configure carrier or pulse frequency coupling. Supply at most one of `ratio` and `offset_hz`. |

### 5.4 Arbitrary waveforms and stores

| Method | Behavior |
|---|---|
| `select_arbitrary(channel, name)`, `set_arb_dc_offset(channel, volts)` | Select a built-in waveform, slot or stored name. Set the DC level with the built-in DC waveform selected. |
| `define_arbitrary(slot, name, *, interpolate=True)`, `resize_arbitrary(slot, sample_count)` | Define or resize a slot. The TG5012A may clear adjacent slots when growing a waveform. |
| `get_arbitrary_info(slot)` | Return the instrument's slot metadata as a string. |
| `download_arbitrary(slot)`, `upload_arbitrary(slot, data)` | Read or write `bytes`. TG5012A slots 1–4 use two bytes per sample, high byte first. The upload must match the slot size. |
| `save_setup(slot)`, `recall_setup(slot)`, `reset()` | Write a preset to instrument memory, apply a preset, or restore instrument defaults. |
| `capture_setup()`, `restore_setup(data)` | Read and restore an opaque, model-specific setup. |
| `is_operation_complete()` | Query the instrument's completion status. |

For `select_arbitrary`, the TG5012A accepts `ARB1` through `ARB4`, a stored
name, or a built-in shape. The built-in names are `DC`, `SINC`, `EXPRISE`,
`LOGRISE`, `RAMPUP`, `RAMPDN`, `TRIANG`, and `SQUARE`. Slot and built-in
names are case-insensitive. Both `define_arbitrary` and `select_arbitrary`
reject double quotes, semicolons, and line breaks in names.

### 5.5 Model-dependent operations

The TG5012A raises `NotSupportedError` for the operations in this table. A model
adapter can implement them using the same public signatures.

| Method | Behavior |
|---|---|
| `get_waveform(channel)`, `get_frequency(channel)`, `get_offset(channel)` | Read the instrument's waveform, frequency (Hz), and offset (V). |
| `get_amplitude(channel, unit=AmplitudeUnit.VPP)`, `get_expected_load(channel)`, `is_output_on(channel)` | Read amplitude in the requested unit, assumed load in ohms or `Load.HIGH_Z`, and main output state. |
| `set_output_limits(channel, low_volts, high_volts)`, `set_output_topology(channel, topology)` | Set voltage limits or topology such as single-ended or differential. |
| `set_sample_rate(channel, samples_per_second)`, `set_noise_bandwidth(channel, hz)`, `set_trigger_delay(channel, seconds)` | Set sampling, noise and trigger timing. |
| `set_harmonics(channel, harmonics)` | Map harmonic order to a pair of relative amplitude and phase in degrees. |
| `set_multitone(channel, tones)` | Supply tuples of frequency (Hz), amplitude (Vpp), and phase (degrees). |
| `set_digital_pattern(channel, pattern, bit_rate, logic_standard)` | Set packed pattern bytes, bits per second, and logic standard. |
| `set_channel_combine(channel, source_channel)`, `set_channel_skew(channel, seconds)` | Combine with another channel or set time skew. Pass `None` to disable combining. |
| `configure_iq(channel, i_waveform, q_waveform, sample_rate)` | Select stored I/Q waveform names and the sample rate in samples per second. |
| `configure_sequence(name, steps)` | Define a sequence of `SequenceStep` values. |
| `arm(channel=None)`, `run(channel=None)`, `stop(channel=None)` | Arm, run, or stop generation for the specified channel or instrument. |
| `list_arbitrary()`, `delete_arbitrary(name)` | List and delete stored waveform names. |
| `measure_frequency()` | Read the input counter in Hz. |
| `get_extension(name)` | Obtain a named, model-specific interface. |

`SequenceStep` has `waveforms` (one stored waveform name per channel),
`repeat=1`, `wait_for=None`, `next_step=None`, `event_jump=None`,
`jump_immediate=False`, and `markers=()`.

### 5.6 `selftest_interface(channels=(1,))`

Bench diagnostic. Disconnect the DUT before running it. The test changes
settings, briefly enables each selected main output, and attempts to turn
it off even if a check fails. An unconfirmed output disable stops the test.
The diagnostic leaves the test settings in place.

Returns `identity`, `adapter`, `calls` and `features`. Each call records its
result or exception, with unsupported checks reported separately. Progress
goes to the driver logger at INFO level.

## 6. Manual-mode handling

The driver talks to a VISA instrument. Manual operation belongs to the caller.

## 7. Behavioral contracts

- SCPI traffic goes to Python logging at DEBUG level.
- `check_errors` and `wait_opc` control the post-write checks.
- `set_timeout`, `query_raw` and `write_raw` work on an open VISA session.
- One instance is for use from one thread, like the supply and load drivers.

## 8. Multi-instance naming

Each `SignalGenerator` has its own VISA session and adapter. Use one instance
per chassis so channel selection and the next command use the same session.

## 9. Error semantics summary

| Error | Meaning |
|---|---|
| `NotConnectedError` | The required connection or adapter is missing. |
| `ChannelError` | The channel is outside the adapter's range. |
| `SCPIError` | The generator reports a command, execution or query error, or sends an invalid protocol response. |
| `NotSupportedError` | The adapter does not implement the operation or setting. |
| `ValueError` | Invalid input to the Python API. |
| VISA exception | Opening, reading, writing or closing the session failed. |

## 10. Bijection notes

### 10.1 Driver binding

For an equipment declaration using this driver, the VISA bench field is
`visa`. Generated Python can construct `SignalGenerator(visa_address=address,
timeout_ms=timeout)`. Terminal and Bench callers can pass the address
positionally. The TG5012A uses a VISA ASRL resource over its virtual USB COM
port. Open the driver with `connect()` followed by `initialize()`.

### 10.2 Operation arguments

Use the method names, parameter names, defaults, and allowed values in §5
when drafting DSL, schema, and emitted calls. Channel, slot, count, PRBS order,
and pulse range arguments are integers. Enable flags are booleans. Convert
quantities to the method's specified units before calling it. Keep channel
indices separate from instrument memory slots.

The TG5012A's supported operations appear in §§5.1–5.4. The methods in §5.5
require model support. Raw I/O and `selftest_interface()` are diagnostic APIs.
The equipment namespace and DSL verb names are grammar decisions.

### 10.3 Output and cleanup

The cleanup binding uses `off_method = "output"`. Switch off each driven
channel with `output(channel=channel, on=False)` before releasing an owned
session with `close()`. `output(channel=channel, on=True)` enables a main
output. On the TG5012A a successful call reports command acceptance.
The model has no direct output-state query.

Preset recall and binary setup restore apply instrument state. Use these as
explicit operations when exposing them in a grammar. The current grammar
has no signal-generator equipment declaration or code generation.

## 12. Cross-references

- Siblings: `SCPI_PSU_API_Contract_v2.md`, `SCPI_Electronic_Load_API_Contract_v2.md`,
  and `SCPI_Oscilloscope_API_Contract_v2.md`.
- [Aim-TTi TG5012A programming manual](https://resources.aimtti.com/manuals/TG5012A_2512A_5011A%2B2511A_Instructions-Iss8.pdf)

## 13. Conformance summary

Import `SignalGenerator` from `labscpi`, open and initialize it, then drive the
channel through the facade. Adapter selection, command dispatch, execution
errors and independent VISA cleanup are covered by the library tests.
