---
doc_id: scpi-psu-api-contract-v2
title: SCPI PSU — Driver API Contract
type: api_contract
domain: bijective_procedures
language: en
version: "2.0.0"
status: current
audience: [validator, codegen, test, llm]
package: labscpi
class_name: PowerSupply
facade_module: labscpi.psu_scpi
transports: [ASRL, USB, TCPIP, GPIB]
default_timeout_ms: 3000
related:
 - bijective-procedure-spec-v2
 - procedure-json-schema-v2
 - equipment-and-inventory-v2
 - helpers-api-contract-v2
 - lifecycle-and-cleanup-v2
description: "Specifies the public API of the PowerSupply driver class: constructor signature, lifecycle, the methods the labscpi pack's generated code and device declaration call (§2), logging behavior, multi-instance naming, and the v2 stability promise."
---

# SCPI PSU — Driver API Contract

This document specifies the **stable public API** of the `PowerSupply` class shipped by the `labscpi` package. The labscpi pack declares how the platform creates, opens, switches off and closes an instance (its `rules_index.json` `devices.psu`), and its code generation (`psu_codegen.py`) emits calls to a fixed set of methods on it. The signatures listed here are part of the v2.0.0 driver API contract: any incompatible change requires bumping the pack version (`labscpi@2.1.0` or higher) and re-pinning every procedure's `meta.labscpi_pack` field.

This is a **contract** document, not an implementation guide. The implementation lives in `labscpi.psu_scpi.PowerSupply` and is exercised by the library's tests under `tests/`. The implementation MAY change freely within the v2.x series provided the contract here continues to hold.

> **Scope of this contract.** Only the methods the pack calls are part of the v2.0.0 API contract (§2). The class exposes additional methods (e.g. `selftest_interface`, `configure_serial`, `write_direct`, `query_direct`) that are part of the wider labscpi developer API but are not called by generated code. Those methods may evolve at the implementer's discretion within v2.x; this doc neither pins nor versions them.

---

## 1. Module location and imports

### 1.1 Class location

The class lives in the module:

```
labscpi.psu_scpi
```

It is importable from there and from the package itself:

```python
from labscpi import PowerSupply           # what the pack's device declaration names
from labscpi.psu_scpi import PowerSupply
```

The pack's device declaration names the driver as `{"module": "labscpi", "call": "PowerSupply"}`; the platform's device runner (`rules_packager_base.devices`) imports it from there. Generated `test.py` files contain no import of the class.

### 1.2 Internal module structure (informational)

The class is defined in `labscpi.psu_scpi` and is one of three brand-agnostic SCPI driver façades in the `labscpi` package (the siblings are `labscpi.eload_scpi.ElectronicLoad` and `labscpi.oscilloscope_scpi.Oscilloscope`). The package `__init__` re-exports all three.

### 1.3 Pack version coupling

The class ships in `labscpi` 2.0.x (since `labscpi@2.0.0`).

### 1.4 Stability promise

For the lifetime of v2.0.0 of this pack:

- No method signature listed in §2 may be removed or have its parameter list narrowed.
- No method may change its return type.
- New keyword-only parameters MAY be added with safe defaults (additive change), provided codegen continues to emit calls that omit the new parameter. Any such addition requires an entry in the pack changelog and bumps the pack PATCH version.
- Method names listed in §2 are reserved: a future v2.x.y MAY add new methods on the class, but MUST NOT shadow names defined in §2.

Breaking signature changes (parameter rename, removal, type change, return-type change) are MAJOR-version events that require a new doc and a new schema.

### 1.5 What this doc does NOT cover

- The canonical text grammar that maps procedure steps to method calls. See `PSU_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1), "Verbs and forms".
- The substitution rules that turn inventory entries into module-level constants (`<ID>_VISA`, `<ID>_TIMEOUT_MS`, `<ID>_CHANNELS`, `<ID>_REMOTE`). 
- The lifecycle scaffolding (`open_devices` at the start of `main()`'s `try:`, the switch-off and `close()` in the `finally:` cleanup). 
- The pack's per-op code generation (`psu_codegen.py`). 
- The wider labscpi developer API: `selftest_interface`, `configure_serial`, `write_direct`, `query_direct`, `is_connected`. These are out of scope.

---

## 2. Class API summary

The public surface of `labscpi.PowerSupply` the pack calls in v2.0.0 is eighteen entry points: five lifecycle methods (constructor, `connect`, `initialize`, `set_timeout`, `close`), twelve operator-facing ops, and `output_all`, the declaration's switch-off at a code test's end.

| Entry point | Signature | Purpose |
|---|---|---|
| `__init__` | `(visa_address, *, timeout_ms=3000, check_errors=True, wait_opc=True, logger=None, rm=None, defer_init_io=True)` | Construct an instance bound to one VISA resource. No I/O. |
| `connect` | `() -> None` | Open the VISA session against `visa_address`. |
| `initialize` | `() -> None` | Identify the instrument, bind a brand adapter and run its start-up step. |
| `set_timeout` | `(timeout_ms: int) -> None` | Retarget the VISA I/O timeout (declaration `set_timeout`). Connected instances only (`NotConnectedError` otherwise). |
| `set_voltage` | `(channel: int, volts: float) -> None` | Set the channel's voltage setpoint. Maps `psu.set_voltage`. |
| `set_current` | `(channel: int, amps: float) -> None` | Set the channel's current limit. Maps `psu.set_current`. |
| `set_max_current` | `(channel: int) -> None` | Set the channel's current limit to the model's maximum. Maps `psu.set_max_current`. |
| `output` | `(channel: int, on: bool) -> None` | Enable or disable the channel's output. Maps `psu.output`, and the declaration's switch-off. |
| `measure_voltage` | `(channel: int) -> float` | Read the channel's measured voltage (V). Maps `psu.measure_voltage`. |
| `measure_current` | `(channel: int) -> float` | Read the channel's measured current (A). Maps `psu.measure_current`. |
| `set_ovp` | `(channel: int, volts: float, on: bool = True) -> None` | Set the OVP threshold and switch the protection on (`on=False`: off). Generated code passes `on=True`. |
| `set_ocp` | `(channel: int, amps: float, on: bool = True) -> None` | Set the OCP threshold, as `set_ovp`. Generated code passes `on=True`. |
| `sense_remote` | `(channel: int, on: bool) -> None` | Configure 4-wire (remote) sensing. |
| `output_all` | `(on: bool) -> None` | Every output of the model on or off: the declaration's switch-off at a code test's end (`safe_off.all`, `on=False`), never generated code (a procedure writes one `psu.output` step per channel, or that step in a loop over the channels: `@FOR ch IN [1, 2]` / `<n>. Set <ID> CH${ch} output = ON.` / `@ENDFOR`). The outputs are the adapter's `channel_count`; a model the library does not list: outputs 1 to 4, each one past the first selected first — the instrument refusing the selection (an SCPI error) or the adapter knowing it has none: the model has no such output, the sweep ends there and nothing is reported; a timeout, a lost connection, a refused switch or a state read back wrong is a failure. Each output is tried even when another fails, then `PSUError` names those that did not switch (a model not listed: with the advice to add the model and its number of outputs to the driver, its adapter's `channel_count`). |
| `tracking` | `(mode: str) -> None` | Set the whole supply's tracking mode. Grammar: `"INDEP"`, `"SERIES"`, `"PARALLEL"`; the driver sends any mode upper-cased (`OUTP:TRAC <mode>`). |
| `write_raw` | `(cmd: str) -> None` | Send a raw SCPI command. Maps `psu.write_raw`, and the declaration's raw write. |
| `query_raw` | `(cmd: str) -> str` | Send a raw SCPI query and return the response string. Maps `psu.query_raw`, the declaration's raw query and `identify` (`*IDN?`). |
| `close` | `() -> None` | Release the VISA session. Idempotent. |

The constructor, the lifecycle methods (`connect`, `initialize`, `set_timeout`, `close`) and the twelve op methods are the names the pack calls for any procedure that uses a `psu` equipment entry, and `output_all` the one its declaration's switch-off calls at a code test's end, never generated code. Generated code does NOT emit any other method name on a `PowerSupply` instance; it passes every argument by keyword (`channel=`, `volts=`, `amps=`, `on=`, `mode=`, `cmd=`).

### 2.1 Wiring check

There is no code-to-JSON inspector: `test.py` is generated from the procedure, one way. What holds the names and signatures above to the class is the pack's driver wiring check (`rules_packager_base.pack_driver_check`): it runs each step's generated calls, and the declaration's create / open / set_timeout / raw / identify / switch-off / close calls, against a stand-in bound to the real class's signatures, and reports a call to a method the class does not have or with arguments its signature refuses.

Handwritten test code MAY call any method on the class.

### 2.2 Demoted / infrastructural methods (not called by generated code)

The class also exposes additional methods that are part of the wider labscpi developer API but are not called by generated code in v2.0.0:

| Method | Decision | Reason |
|---|---|---|
| `configure_serial` | DEMOTE | ASRL config, between `connect()` and `initialize()`; bench-wiring concern. |
| `write_direct` / `query_direct` | DEMOTE | Raw passthrough without error/OPC checks; debugging only. |
| `is_connected` | INFRA | Connection-state property; not procedure-author surface. |
| `selftest_interface` | DEMOTE | Diagnostic adapter probe. |

These methods may evolve at the implementer's discretion within v2.x; this doc does not pin their signatures.

---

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
 logger: Optional[logging.Logger] = None,
 rm: Optional["pyvisa.ResourceManager"] = None,
 defer_init_io: bool = True,
) -> None: ...
```

### 3.2 Parameters

| Parameter | Type | Required? | Default | Notes |
|---|---|---|---|---|
| `visa_address` | str | yes | — | IVI-VISA resource string. Examples: `"ASRL3::INSTR"`, `"TCPIP0::192.168.1.10::INSTR"`. The constructor records the value but does not validate it; the address is exercised at `connect()` time. |
| `timeout_ms` | int | no | `3000` | VISA I/O timeout per call, in milliseconds. The platform passes the device's `timeout_ms` setting (`<ID>_TIMEOUT_MS` in `test.py`; the pack's default is also `3000`). |
| `check_errors` | bool | no | `True` | Read the error queue (`SYST:ERR?`) after every write and every query and raise `SCPIError` on a non-zero entry. The platform does NOT pass this; it takes the default. |
| `wait_opc` | bool | no | `True` | Block on `*OPC?` after every write. The platform does NOT pass this; it takes the default. |
| `logger` | `logging.Logger \| None` | no | `None` | Optional Python logger; emits SCPI trace at DEBUG level. The platform does NOT pass this. |
| `rm` | `pyvisa.ResourceManager \| None` | no | `None` | Optional pre-built ResourceManager (advanced use). The platform does NOT pass this; the driver fetches pyvisa's on `connect()`. |
| `defer_init_io` | bool | no | `True` | When `True`, the constructor and `connect()` perform no `*IDN?` / adapter-bind I/O; the caller MUST invoke `initialize()` explicitly to identify the instrument. The platform's bring-up calls `connect()` then `initialize()`, so the default is the right choice. |

### 3.3 Constructor side effects

The constructor is **pure**: it records arguments on `self`, allocates internal state slots (`self._resource = None`, `self._session = None`, etc.), and returns. No VISA library is touched, no port is opened, no I/O is performed. This is the `defer_init_io=True` contract.

The constructor never raises at the platform's call site. A bad `visa_address` (e.g. malformed) still constructs successfully; the failure surfaces at `connect()`.

### 3.4 Platform call site
The pack's device declaration (`rules_index.json`, `devices.psu`) says how an instance is made, opened, switched off and closed:

```json
"driver": {"module": "labscpi", "call": "PowerSupply"},
"create": {"args": ["$visa"], "kwargs": {"timeout_ms": "$timeout_ms"}},
"open": [{"call": "connect"}, {"call": "initialize"}],
"reset": [],
"close": [{"call": "close"}],
"safe_off": {"order": 20, "each_channel": "$channels", "calls": [{"call": "output", "kwargs": {"channel": "$channel", "on": false}}]}
```

At the start of a run, `test.py` calls `open_devices(ctx, res, devices, INVENTORY)`; for each power supply driven remotely that the run owns it does the equivalent of:

```python
psu1 = PowerSupply(PSU1_VISA, timeout_ms=PSU1_TIMEOUT_MS)
psu1.connect()
psu1.initialize()
```

`visa_address` is passed positionally and `timeout_ms` by keyword. No other constructor parameters are passed. A supply driven by hand (`PSU1_REMOTE = False`) is not created. A supply the run does not own — one a Bench session already holds (`ctx.devices`) or an inventory `instance` — is adopted as it is: not created or opened, and not closed at the end (§4.4).

---

## 4. Lifecycle

### 4.1 `connect()`

```python
def connect(self) -> None: ...
```

Opens the VISA session against `self.address`. On entry: `self._connected == False`. On normal exit: `self._connected == True`, `self._resource` is a live `pyvisa.Resource`, `self._session` is a configured `_Session`.

The call is idempotent on a connected instance (returns immediately). Without `pyvisa` the module does not import at all (`ImportError`: `labscpi/__init__` imports the scope facade, which imports `pyvisa.constants`), so `connect()`'s own pyvisa check is never reached. On address resolution / port-busy / permission-denied, the underlying `pyvisa` exception propagates (typically `pyvisa.errors.VisaIOError`); there is no retry. The terminations are set to `\n` and the VISA timeout to `timeout_ms`.

When `defer_init_io=False`, `connect()` additionally calls `initialize()` before returning. The default `defer_init_io=True` keeps the two calls separate so the bring-up reads as connect-then-init.

### 4.2 `initialize()`

```python
def initialize(self) -> None: ...
```

Issues `*IDN?`, parses the identity string into `(vendor, model, serial, firmware)`, picks the adapter for the instrument's brand and model (Rigol, Rohde&Schwarz, Aim-TTi with its CPX400DP and CPX200DP models, EA Elektro-Automatik with its PS 9080 model; any other instrument gets the generic SCPI adapter), and binds it to `self._adapter`. Then calls `self._adapter.startup()`, the adapter's own start-up step: most adapters do nothing; the EA 9080 adapter stops waiting on `*OPC?` after each write and takes remote control (`SYST:LOCK ON`, released by `close()` with `SYST:LOCK OFF`); the two CPX adapters switch the `SYST:ERR?` check off.

On `not self._connected`: raises `NotConnectedError` (defined in `labscpi.psu_scpi` as a subclass of the module's own base `PSUError`, beside `ChannelError`, `RangeError`, `SCPIError` and `NotSupportedError`; the scope and load modules have their own trees).

The call is idempotent: `initialize()` on an already-initialized instance returns immediately. The brand-adapter binding is permanent for the session. It logs one INFO line naming the adapter (§7.1).

`initialize()` does NOT set the output, the voltage or the current limit: the driver sends nothing that sets them (it does not switch an output OFF).

### 4.3 `close()`

```python
def close(self) -> None: ...
```

Releases the underlying VISA resource. Idempotent: calling `close()` on an unopened or already-closed instance is a no-op (returns immediately when no resource is open).

The implementation calls `self._adapter.shutdown()` (swallowed on failure; the EA 9080 adapter sends `SYST:LOCK OFF`), then `self._resource.close()`, then resets the internal state slots to their pre-`connect()` values. Adapter shutdown failures are caught and ignored; a failure of the resource's own `close()` propagates to the caller (the instance is reset anyway; the platform records it as a close failure and goes on).

### 4.4 Platform lifecycle pattern

The generated `test.py` holds one device per declared `psu` equipment id; the platform's device runner (`rules_packager_base.devices`) creates, switches off and closes it as the pack declares. The pattern:

```python
def main(inventory=None, ctx=None):
 # ...
 devices = {}
 psu1 = None
 try:
 open_devices(ctx, res, devices, INVENTORY) # owned ones: create, connect(), initialize(); held ones adopted
 psu1 = devices.get('PSU1')
 # ... step bodies, including psu1.set_voltage(...), psu1.output(...) ...
 except BaseException as _exc:
 # ...
 finally:
 with stop_signals_ignored():
 _cleanup(ctx, devices, res)
```

`_cleanup` switches each supply off — `output(channel=<ch>, on=False)` on each channel of its `<ID>_CHANNELS` list, after the electronic loads (switch-off order 20 vs 10) — asks a SAFE STATE of one driven by hand, then calls `close()` on every device the run owns. A supply the run only adopted (held by a Bench session) is never closed, and is switched off only when the gate `owned or not ctx.keep_state or (res.stopped and ctx.switch_off_on_stop)` holds — `res.stopped` being set by a stop at a failed limit and by `@ABORT`; when the gate is false the cleanup leaves its output state unchanged. The same gate applies to the SAFE STATE question of a supply driven by hand (the run owns none).

The variable name `psu1` is the lowercased equipment id with all underscores preserved. For `<ID> = "PSU_AUX"`, the variable is `psu_aux`.

---

## 5. Per-method specifications

### 5.1 `set_voltage`

```python
def set_voltage(self, channel: int, volts: float) -> None: ...
```

Set the specified channel's voltage setpoint.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. Generated code passes the step's channel number. |
| `volts` | float | Voltage setpoint in volts (SI base). Generated code passes the step's value in V (a literal, or the `setpoint(...)` read of a `${...}`). |

**Returns** `None` on success.

**Raises:**
- `NotConnectedError` if called before `connect()` (and fails with no adapter bound if called before `initialize()`).
- `ChannelError` for a channel below 1, or one the model does not have (CPX400DP / CPX200DP: 1-2; EA 9080: 1). The general Aim-TTi adapter has no such check: it sends `INST:NSEL <ch>` as given and, when the instrument refuses it for a channel other than 1, raises `NotSupportedError`.
- `SCPIError` if `check_errors=True` (the constructor default) and the instrument's error queue contains a non-zero entry after the command, or when the read-back setpoint differs (below).
- `pyvisa.errors.VisaIOError` on transport failure (port closed mid-write, read timeout, etc.). All exceptions propagate uncaught — the run's handler catches them.

**Generated call site** (`psu.set_voltage`):

```python
 if PSU1_REMOTE:
 psu1.set_voltage(channel=1, volts=28.0)
 else:
 _rb_prompt("<the step's line>", res.log)
```

**Behavior notes:**
- The driver delegates to the bound brand adapter's `set_voltage(channel, volts)`. The generic adapter (Rigol, R&S, Aim-TTi and EA inherit it) selects the channel (`INST:NSEL <ch>`, falling back to `INST:SEL CH<ch>`), sends `SOUR:VOLT <volts>`, then reads the setpoint back (`SOUR:VOLT?`) and raises `SCPIError` (`Voltage set verification failed`) when it differs by more than 0.01 V. The CPX400DP / CPX200DP adapters send `V<ch> <volts>` (3 decimals) with no read-back; the EA 9080 sends no channel selection.
- Range clipping is brand-dependent. Out-of-range values may raise `SCPIError` (an instrument error, or the read-back check of a clipped value), or saturate at the model's max. The driver layer does not impose a uniform behavior; the bench owner is responsible for matching procedure values to the installed PSU's range.

### 5.2 `set_current`

```python
def set_current(self, channel: int, amps: float) -> None: ...
```

Set the specified channel's current limit.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `amps` | float | Current limit in amperes (SI base). |

**Returns** `None` on success. **Raises** as per §5.1 (the generic adapter reads the limit back with `SOUR:CURR?`, 0.01 A tolerance).

**Generated call site** (`psu.set_current`):

```python
 if PSU1_REMOTE:
 psu1.set_current(channel=1, amps=15.0)
```

The generic adapter sends `SOUR:CURR <amps>`; the CPX adapters `I<ch> <amps>`. The semantics are "set the limit at which the supply transitions from CV to CC". The supply remains in CV mode (sourcing the voltage setpoint) until the load draws `amps`; then it transitions to CC mode (sourcing `amps`, lowering voltage as needed).

### 5.3 `output`

```python
def output(self, channel: int, on: bool) -> None: ...
```

Enable or disable the channel's output.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `on` | bool | `True` enables output; `False` disables. |

**Returns** `None` on success. **Raises** as per §5.1, plus `SCPIError` (`<vendor> <model>: output <ch> did not switch ON|OFF (state read back)`) when an adapter that reads the state back reads the other state.

**Generated call site** (`psu.output`):

```python
 if PSU1_REMOTE:
 psu1.output(channel=1, on=True)
 else:
 _rb_prompt("<the step's line>", res.log)
```

Generated code keeps no output-state tracker, and the driver keeps no per-channel on/off state visible to the caller: the cleanup switches off every channel of `<ID>_CHANNELS`, on or not (§4.4).

The driver delegates to the bound brand adapter's `output(channel, on)`: the generic adapter selects the channel and sends `OUTP ON` / `OUTP OFF` (falling back to `OUTP CH<ch>,ON|OFF`); R&S and EA send `OUTP:STAT ON|OFF`, Aim-TTi `OUTP <ch>,ON|OFF`, the CPX adapters `OP<ch> 1|0`. The generic, Rigol, EA 9080 and CPX adapters then read the state back (`OUTP?` / `OUTP:STAT?`, CPX `OP<ch>?`; no answer: it carries on); the R&S, general Aim-TTi and general EA adapters do not.

---

## 6. Manual-mode handling

### 6.1 No driver-side manual mode

Unlike a driver that takes a manual-override flag, the `PowerSupply` class has **no driver-side manual mode**. The class always opens the VISA port on `connect()` and always sends SCPI on `set_voltage()`/`set_current()`/`output()`. There is no `manual_override` constructor parameter.

Manual operation is entirely handled by generated branching: when `<ID>_REMOTE = False`, `test.py` runs the manual branch (`_rb_prompt(...)`, or the helper `read_measurement(...)` for a reading) instead of the driver call, and the platform never creates the `PowerSupply` for that id (`open_devices` leaves its `devices` entry `None`). A device driven one way only (its declaration's `drive_modes`) gets that branch alone, with no `if`.

### 6.2 Generated branches

The pattern is fixed:

```python
 if PSU1_REMOTE:
 psu1.set_voltage(channel=1, volts=28.0)
 else:
 _rb_prompt("<the step's line>", res.log)
```

When `PSU1_REMOTE = False`, the `psu1` variable is `None`, and the `else:` branch fires for every `psu1.*` call site in the test. A reading's manual branch is `record_measurement(results, <ref>, read_measurement("<the step's line>", res.log, default_unit='V'), unit='V', res=res)`. The cleanup's switch-off asks the operator `SAFE STATE: Ensure PSU1 output is OFF.` instead of calling `output`.

### 6.3 Why no driver-side manual mode

The labscpi PSU class predates the bijective codegen by years and was designed assuming the driver always talks to hardware. The generated `if/else` branching subsumes the use-cases that a driver-side manual mode would serve, with the added benefit that the operator-friendly prompt text is part of `test.py` (operator-readable, version-controlled with the procedure) rather than a static string in the driver's Python code.

This is a deliberate design difference from a driver with a `manual_override` flag: such a flag exists for non-codegen callers (REPL, alternate test harnesses) that don't emit the `prompt(...)` branch themselves. The labscpi classes have no such non-codegen use case in v2.0.0, so the simpler "always-remote, codegen branches" model fits.

---

## 7. Behavioral contracts

### 7.1 Logging

The class does NOT append per-call log lines to a per-test list (as a driver taking a `log_list` parameter would). It uses Python's `logging` module: a `logger` parameter at construction (default `logging.getLogger(__name__ + ".psu")`), DEBUG-level SCPI trace. `initialize()` logs one INFO line naming the adapter it picked, from its class name and the `*IDN?` vendor and model (`power supply: adapter EA9080Adapter (EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T)`), or the maker no adapter knows (`power supply: generic adapter (maker 'ACME' not known)`).

This is a deliberate contract difference from such a driver: SCPI traffic is verbose and machine-parseable; the per-test `res.log` is operator-readable and step-grained. Generated code emits `step_progress(...)` per step and lets the SCPI trace and the adapter line stay in the Python logger, not in `res.log`. The library attaches no handler to its loggers: they reach a log only where the caller attaches one (the Bench's equipment self-test does, for its console).

If a bench operator wants to capture the SCPI trace, they configure a Python logging handler in the test runner — outside the generated scaffolding.

### 7.2 Error handling

- `check_errors=True` (constructor default): every write and every query (except a `SYST:ERR?` query) is followed by reading the error queue (`SYST:ERR?`, up to 16 entries); a non-zero entry raises `SCPIError` carrying the error text. A queue that cannot be read is skipped (logged at DEBUG). The CPX400DP / CPX200DP adapters switch this check off at start-up.
- `wait_opc=True` (constructor default): every write is followed by `*OPC?` blocking until the instrument reports completion (then the error queue again). This serializes commands and avoids races where the next command sees stale state. The EA 9080 adapter switches it off at start-up.
- A transport failure propagates as raised (no recovery step, unlike the scope's session).
- A model adapter raises the module's `NotSupportedError` for an operation its model does not support, worded `"<operation> not supported on this model"`, as the base adapter's `set_max_current` does when the instrument accepts none of its forms. The facade passes it on unchanged, and `selftest_interface` reports it as not supported, not as a failure; any other refusal of the base adapter's generic SCPI raises `SCPIError` (first bullet).

Both flags are constructor-controlled and the platform never overrides them. The defaults are the safe choice for bench bring-up.

### 7.3 Thread safety

The class is **not** thread-safe. A single `PowerSupply` instance MUST NOT be used from more than one thread concurrently. Generated tests are single-threaded; this is fine for the codegen contract. Hand-written test code that wants concurrency must guard the instance with its own lock.

### 7.4 Reentrancy

`connect()`, `initialize()`, `close()`, `set_voltage()`, `set_current()`, `output()` are NOT safe to call recursively from a signal handler. The session uses `pyvisa`'s blocking I/O, which is not signal-safe.

---

## 8. Multi-instance naming

When a procedure declares two or more `psu` equipment ids, the platform creates one `PowerSupply` instance per id, and `test.py` has module-level constants and a local variable per id.

### 8.1 Worked example

For:

```
## Equipment
PSU1 : psu channels=[1]
PSU2 : psu channels=[1]
```

with inventory:

```json
{
 "PSU1": {"type": "psu", "visa": "ASRL3::INSTR", "timeout_ms": 5000, "remote": true},
 "PSU2": {"type": "psu", "visa": "ASRL5::INSTR", "timeout_ms": 5000, "remote": true}
}
```

`test.py` has the constants (one per declared setting, in the declaration's order, then the drive mode) and the inventory over them:

```python
PSU1_VISA = 'ASRL3::INSTR'
PSU1_TIMEOUT_MS = 5000
PSU1_CHANNELS = [1]
PSU1_REMOTE = True
PSU2_VISA = 'ASRL5::INSTR'
PSU2_TIMEOUT_MS = 5000
PSU2_CHANNELS = [1]
PSU2_REMOTE = True

INVENTORY = {
 "PSU1": {"pack": "labscpi_pack", "type": "psu", "remote": PSU1_REMOTE, "visa": PSU1_VISA, "timeout_ms": PSU1_TIMEOUT_MS, "channels": PSU1_CHANNELS},
 "PSU2": {"pack": "labscpi_pack", "type": "psu", "remote": PSU2_REMOTE, "visa": PSU2_VISA, "timeout_ms": PSU2_TIMEOUT_MS, "channels": PSU2_CHANNELS},
}
```

and the bring-up, inside `main()`'s `try:`:

```python
open_devices(ctx, res, devices, INVENTORY)
psu1 = devices.get('PSU1')
psu2 = devices.get('PSU2')
```

`<ID>_CHANNELS` is the sorted union of the equipment line's channels, the inventory's and every channel a step names: the list the cleanup switches off. The two instances are independent: separate VISA sessions, separate brand adapters, separate timeouts. They share no state.

### 8.2 Local variable name derivation

The local variable name is the lowercased equipment id with underscores preserved:

| Equipment id | Local variable |
|---|---|
| `PSU1` | `psu1` |
| `PSU2` | `psu2` |
| `PSU_AUX` | `psu_aux` |

The derivation is `<id>.lower()` with every non-word character turned into `_` (an id not starting with a letter gets a leading `_`, a Python keyword a trailing one), so the name is always a valid Python identifier; the constants' prefix is the same name upper-cased.

### 8.3 Channels of one chassis

One `<ID>` is one physical supply, whatever its channel count: every step names its channel (`channel=<n>` in the call), and one `PowerSupply` instance drives all of them through one VISA session. There is no per-channel id and no per-id channel constant.

---

## 9. Error semantics summary

| Method | Raises | Notes |
|---|---|---|
| `__init__` | none | Pure constructor; never raises. |
| `connect` | `pyvisa.errors.VisaIOError` | Raises on address-resolution failure. Without pyvisa the module does not import (`ImportError`). |
| `initialize` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError` | Raises if `connect()` was not called, `*IDN?` fails, or the adapter's start-up fails (EA 9080 `SYST:LOCK ON`). |
| `close` | the resource's own close error | Adapter shutdown failures swallowed; idempotent. |
| `set_timeout` | `NotConnectedError` | Before `connect()`. |
| `set_voltage` | `NotConnectedError`, `ChannelError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ValueError` | Out-of-range behavior is brand-dependent (see §5.1); `ValueError` when the read-back has no number. |
| `set_current` | `NotConnectedError`, `ChannelError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ValueError` | As above. |
| `set_max_current` | `NotSupportedError` (no form accepted), plus as `set_voltage` | Tries `SOUR:CURR:LIM MAX`, `SOUR:CURR MAX`, `SOUR:CURR:MAX`, `SOUR:CURR:LIMIT MAX`. |
| `output` | `NotConnectedError`, `ChannelError`, `SCPIError`, `pyvisa.errors.VisaIOError` | `SCPIError` also on a read-back of the other state. |
| `measure_voltage`, `measure_current` | `NotConnectedError`, `ChannelError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ValueError` | `ValueError`: no number in the reply. |
| `set_ovp`, `set_ocp`, `sense_remote`, `tracking`, `write_raw`, `query_raw` | `NotConnectedError`, `ChannelError` (channel ones), `SCPIError`, `pyvisa.errors.VisaIOError` | |

Before `initialize()` a connected instance has no adapter: an op method fails its internal check (`AssertionError`). The run's `except BaseException` handler catches every exception type listed above; generated code does NOT need per-call try/except wrappers around the op methods. The platform's cleanup attempts every switch-off and every `close()` itself, recording a failure and going on.

---

## 10. Bijection notes

### 10.1 The driver is on the code-side only

The methods specified here appear only in the generated `test.py` and the pack's device declaration. Canonical text (`procedure_text.md`) and `procedure.json` never name `PowerSupply` or any of its methods — the canonical text uses verb forms (`Set`, `Measure`, `Send raw SCPI to`, `Query raw from`) and the JSON uses the abstract op names (`psu.set_voltage`, `psu.set_current`, `psu.output`, …).

### 10.2 No code-to-JSON recognition

The direction is one way: the procedure (text ⇄ JSON) generates `test.py`. Nothing reads a `test.py` back into JSON, so no AST pattern of a call is part of this contract. The driver wiring check (§2.1) is what runs the generated calls against the class.

### 10.3 Method-name ABI

Renaming any of the names in §2 is a v3.0.0 event because:

1. The pack's code generation (`psu_codegen.py`) writes the names and their keyword arguments into every generated `test.py`.
2. The pack's device declaration (`rules_index.json`, `devices.psu`) names `PowerSupply`, `connect`, `initialize`, `output`, `output_all`, `close`, `set_timeout`, `query_raw` and `write_raw`.
3. `PSU_Text_Procedure_v2.md`'s "Verbs and forms" table names each method.
4. Existing `test.py` files are not regenerated by the Bench: they keep calling the old names.

Adding new methods to the class does not break anything; renaming is a coordinated change of those files plus a doc-version bump. The v2.0.0 method names are the contract.

### 10.4 What about the wider class API?

Methods like `selftest_interface`, `configure_serial`, `write_direct` and `query_direct` exist on the class but are not called by generated code. They remain available to handwritten test code (the Bench's equipment self-test runs `selftest_interface`).

---

## 12. Cross-references

- `PSU_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1) — the authoring rules for the canonical text; its "Verbs and forms" table maps each step form to the method it calls.
- Sibling: `SCPI_Electronic_Load_API_Contract_v2.md` — the parallel API contract for the `eload` type.
- Sibling: `SCPI_Oscilloscope_API_Contract_v2.md` — the parallel API contract for the `scope` type.
- Legacy: `labscpi_PSU_CODEGEN_client_usage.md` v1.x — the predecessor doc this one replaces.

---

## 13. Conformance summary

A `labscpi` installation conforms to this contract iff:

1. The class `labscpi.PowerSupply` (also `labscpi.psu_scpi.PowerSupply`) exists and is importable.
2. Its constructor signature matches §3.1 exactly (positional `visa_address`, keyword-only `timeout_ms`, `check_errors`, `wait_opc`, `logger`, `rm`, `defer_init_io` with the documented defaults).
3. Each method in §2 is exposed at the documented name with the documented signature.
4. `connect()` opens the VISA session; `initialize()` issues `*IDN?`, binds a brand adapter and runs its start-up; `close()` releases the session idempotently.
5. `set_voltage`, `set_current`, `output` raise `NotConnectedError` when called before `connect()`; otherwise they delegate to the brand adapter and surface SCPI errors as `SCPIError`.
6. The constructor is pure (no I/O when `defer_init_io=True`).
7. The class does not introduce a driver-side `manual_override` parameter (per §6.1).
8. Method names listed in §2 are not shadowed by future v2.x.y additions.

The validator does not directly check (1)–(8); they are enforced by the library's own tests under `tests/` and the pack's driver wiring check (§2.1). A procedure pinned to `labscpi@2.0.0` whose installed wheel fails any of the above is a packaging bug, not a procedure bug.
