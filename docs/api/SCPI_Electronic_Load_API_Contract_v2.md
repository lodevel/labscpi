---
doc_id: scpi-eload-api-contract-v2
title: SCPI Electronic Load — Driver API Contract
type: api_contract
domain: bijective_procedures
language: en
version: "2.0.0"
status: current
audience: [validator, codegen, test, llm]
package: labscpi
class_name: ElectronicLoad
facade_module: labscpi.eload_scpi
transports: [ASRL, USB, TCPIP, GPIB]
default_timeout_ms: 3000
related:
 - bijective-procedure-spec-v2
 - procedure-json-schema-v2
 - equipment-and-inventory-v2
 - helpers-api-contract-v2
 - lifecycle-and-cleanup-v2
description: "Specifies the public API of the ElectronicLoad driver class: constructor signature, lifecycle, the methods the labscpi pack's generated code and device declaration call (§2), logging behavior, multi-instance naming, and the v2 stability promise."
---

# SCPI Electronic Load — Driver API Contract

This document specifies the **stable public API** of the `ElectronicLoad` class shipped by the `labscpi` package. The labscpi pack declares how the platform creates, opens, switches off and closes an instance (its `rules_index.json` `devices.eload`), and its code generation (`eload_codegen.py`) emits calls to a fixed set of methods on it. The signatures listed here are part of the v2.0.0 driver API contract: any incompatible change requires bumping the pack version (`labscpi@2.1.0` or higher) and re-pinning every procedure's `meta.labscpi_pack` field.

This is a **contract** document, not an implementation guide. The implementation lives in `labscpi.eload_scpi.ElectronicLoad` and is exercised by the library's tests under `tests/`. The implementation MAY change freely within the v2.x series provided the contract here continues to hold.

> **Scope of this contract.** Nine ELOAD methods are called by generated code in v2.0.0 — `set_current`, `set_voltage`, `set_power`, `set_output`, `get_voltage`, `get_current`, `get_power`, `write_raw`, `query_raw` — plus the lifecycle methods the device declaration calls: `connect` / `initialize` / `set_timeout` / `close` (and `set_output` for the switch-off). `set_mode` exists for handwritten code (§5.1): the grammar has no mode step, the setter used picks the mode. The class exposes additional methods (`selftest_interface`, `is_connected`) that are part of the wider labscpi developer API. Those out-of-scope methods may evolve at the implementer's discretion within v2.x; this doc neither pins nor versions them.

---

## 1. Module location and imports

### 1.1 Class location

The class lives in the module:

```
labscpi.eload_scpi
```

It is importable from there and from the package itself:

```python
from labscpi import ElectronicLoad           # what the pack's device declaration names
from labscpi.eload_scpi import ElectronicLoad
```

The pack's device declaration names the driver as `{"module": "labscpi", "call": "ElectronicLoad"}`; the platform's device runner (`rules_packager_base.devices`) imports it from there. Generated `test.py` files contain no import of the class.

### 1.2 Internal module structure (informational)

The class is defined in `labscpi.eload_scpi` as one of three brand-agnostic SCPI driver façades in the `labscpi` package. The class structure mirrors `labscpi.psu_scpi.PowerSupply` deliberately (constructor, lifecycle, session, adapter selection); the op names differ (`set_output` / `get_*` here, `output` / `measure_*` there).

The package `__init__` re-exports the class.

### 1.3 Pack version coupling

The class ships in `labscpi` 2.0.x (since `labscpi@2.0.0`).

### 1.4 Stability promise

For the lifetime of v2.0.0 of this pack:

- No method signature listed in §2 may be removed or have its parameter list narrowed.
- No method may change its return type.
- New keyword-only parameters MAY be added with safe defaults (additive change).
- Method names listed in §2 are reserved.

Breaking signature changes are MAJOR-version events that require a new doc and a new schema.

### 1.5 What this doc does NOT cover

- The canonical text grammar that maps procedure steps to method calls. See `ELOAD_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1), "Verbs and forms".
- The substitution rules that turn inventory entries into module-level constants. 
- The lifecycle scaffolding. 
- The pack's per-op code generation (`eload_codegen.py`). 
- The wider labscpi developer API: `selftest_interface`, `is_connected`. These remain out of scope.

---

## 2. Class API summary

The public surface of `labscpi.ElectronicLoad` the pack calls in v2.0.0 is fourteen entry points, plus `set_mode` for handwritten code:

| Entry point | Signature | Purpose |
|---|---|---|
| `__init__` | `(visa_address, *, timeout_ms=3000, check_errors=True, wait_opc=True, logger=None, rm=None, defer_init_io=True)` | Construct an instance bound to one VISA resource. No I/O. |
| `connect` | `() -> None` | Open the VISA session against `visa_address`. |
| `initialize` | `() -> None` | Identify the instrument, bind a brand adapter and run its start-up step. |
| `set_timeout` | `(timeout_ms: int) -> None` | Retarget the VISA I/O timeout (declaration `set_timeout`). Connected instances only (`NotConnectedError` otherwise). |
| `set_current` | `(channel: int, amps: float) -> None` | Set the channel's CC sink current. Maps `eload.set_current`. |
| `set_voltage` | `(channel: int, volts: float) -> None` | Set the channel's CV setpoint. Maps `eload.set_voltage`. |
| `set_power` | `(channel: int, watts: float) -> None` | Set the channel's CP setpoint. Maps `eload.set_power`. |
| `set_output` | `(channel: int, on: bool) -> None` | Enable or disable the channel's input. Maps `eload.output`, and the declaration's switch-off. |
| `get_voltage` | `(channel: int) -> float` | Read the measured input voltage. Maps `eload.measure_voltage`. |
| `get_current` | `(channel: int) -> float` | Read the measured input current. Maps `eload.measure_current`. |
| `get_power` | `(channel: int) -> float` | Read the measured input power. Maps `eload.measure_power`. |
| `write_raw` | `(cmd: str) -> None` | Send a raw SCPI command. Maps `eload.write_raw`, and the declaration's raw write. |
| `query_raw` | `(cmd: str) -> str` | Send a raw SCPI query and return the response string. Maps `eload.query_raw`, the declaration's raw query and `identify` (`*IDN?`). |
| `close` | `() -> None` | Release the VISA session. Idempotent. |
| `set_mode` | `(channel: int, mode: str) -> None` | Ask for the channel's mode (`CC`/`CV`/`CP`), best effort. Not called by generated code (§5.1). |

Generated code does NOT emit any other method name on an `ElectronicLoad` instance; it passes every argument by keyword (`channel=`, `amps=`, `volts=`, `watts=`, `on=`, `cmd=`).

### 2.1 Wiring check

There is no code-to-JSON inspector: `test.py` is generated from the procedure, one way. What holds the names and signatures above to the class is the pack's driver wiring check (`rules_packager_base.pack_driver_check`): it runs each step's generated calls, and the declaration's create / open / set_timeout / raw / identify / switch-off / close calls, against a stand-in bound to the real class's signatures, and reports a call to a method the class does not have or with arguments its signature refuses.

### 2.2 Method name overlaps

Several method names are shared between `PowerSupply` and `ElectronicLoad`:

| Method | Defined on | Notes |
|---|---|---|
| `set_voltage` | both | On PSU: voltage setpoint (`psu.set_voltage`). On ELOAD: CV setpoint (`eload.set_voltage`). |
| `set_current` | both | On PSU: current limit (`psu.set_current`). On ELOAD: CC setpoint (`eload.set_current`). |
| `write_raw`, `query_raw` | both | Raw SCPI write / query. |
| `connect`, `initialize`, `set_timeout`, `close` | both | Lifecycle. |

Each call is on the instance of its own device, so the shared names never collide. The `set_output` (eload) and `output` (psu) methods are NOT overlapping — different names, different semantics.

The `connect`/`initialize` lifecycle pair is shared between all three labscpi classes (`PowerSupply`, `ElectronicLoad`, `Oscilloscope`); each has its own implementation, none of which collide because they're called on different instances.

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
| `visa_address` | str | yes | — | IVI-VISA resource string. |
| `timeout_ms` | int | no | `3000` | VISA I/O timeout per call, in milliseconds. The platform passes the device's `timeout_ms` setting (`<ID>_TIMEOUT_MS` in `test.py`; the pack's default is also `3000`). |
| `check_errors` | bool | no | `True` | Read the error queue (`SYST:ERR?`) after every write and every query and raise `SCPIError` on a non-zero entry. The platform does NOT pass this; takes the default. |
| `wait_opc` | bool | no | `True` | Block on `*OPC?` after every write. The platform does NOT pass this; takes the default. |
| `logger` | `logging.Logger \| None` | no | `None` | Optional Python logger; emits SCPI trace at DEBUG level. The platform does NOT pass this. |
| `rm` | `pyvisa.ResourceManager \| None` | no | `None` | Optional pre-built ResourceManager. The platform does NOT pass this. |
| `defer_init_io` | bool | no | `True` | When `True`, the constructor and `connect()` perform no `*IDN?` / adapter-bind I/O; the caller MUST invoke `initialize()` explicitly. The platform's bring-up always uses the default. |

### 3.3 Constructor side effects

The constructor is **pure**: it records arguments on `self`, allocates internal state slots, and returns. No VISA library is touched, no port is opened, no I/O is performed. This is the `defer_init_io=True` contract.

The constructor never raises at the platform's call site.

### 3.4 Platform call site
The pack's device declaration (`rules_index.json`, `devices.eload`) says how an instance is made, opened, switched off and closed:

```json
"driver": {"module": "labscpi", "call": "ElectronicLoad"},
"create": {"args": ["$visa"], "kwargs": {"timeout_ms": "$timeout_ms"}},
"open": [{"call": "connect"}, {"call": "initialize"}],
"reset": [],
"close": [{"call": "close"}],
"safe_off": {"order": 10, "each_channel": "$channels", "calls": [{"call": "set_output", "kwargs": {"channel": "$channel", "on": false}}]}
```

At the start of a run, `test.py` calls `open_devices(ctx, res, devices, INVENTORY)`; for each load driven remotely that the run owns it does the equivalent of:

```python
eload = ElectronicLoad(ELOAD_VISA, timeout_ms=ELOAD_TIMEOUT_MS)
eload.connect()
eload.initialize()
```

`visa_address` is passed positionally and `timeout_ms` by keyword. No other constructor parameters are passed. A load driven by hand (`ELOAD_REMOTE = False`) is not created. A load the run does not own — one a Bench session already holds (`ctx.devices`) or an inventory `instance` — is adopted as it is: not created or opened, and not closed at the end (§4.4).

---

## 4. Lifecycle

### 4.1 `connect()`

```python
def connect(self) -> None: ...
```

Opens the VISA session against `self.address`. On entry: `self._connected == False`. On normal exit: `self._connected == True`, `self._resource` is a live `pyvisa.Resource`, `self._session` is a configured `_Session`.

The call is idempotent on a connected instance. Without `pyvisa` the module does not import at all (`ImportError`: `labscpi/__init__` imports the scope facade, which imports `pyvisa.constants`), so `connect()`'s own pyvisa check is never reached. On address resolution / port-busy / permission-denied, the underlying `pyvisa` exception propagates; there is no retry. The terminations are set to `\n` and the VISA timeout to `timeout_ms`.

When `defer_init_io=False`, `connect()` additionally calls `initialize()` before returning. The default `defer_init_io=True` keeps the two calls separate.

### 4.2 `initialize()`

```python
def initialize(self) -> None: ...
```

Issues `*IDN?`, picks the adapter for the instrument's brand and model (EA Elektro-Automatik with its EL 9000 series model; any other instrument gets the generic SCPI adapter), and binds it to `self._adapter`. Then calls `self._adapter.startup()`, the adapter's own start-up step: the generic adapter does nothing; the EA adapters take remote control (`SYST:LOCK 1`, released by `close()` with `SYST:LOCK 0`), and the EL 9000 one first stops waiting on `*OPC?` after each write.

On `not self._connected`: raises `NotConnectedError` (defined in `labscpi.eload_scpi` as a subclass of the module's own base `ELoadError`, beside `ChannelError`, `SCPIError` and `NotSupportedError`).

The call is idempotent: once an adapter and an identity are bound it returns immediately. It logs one INFO line naming the adapter (§7.1).

`initialize()` does NOT set the mode, the setpoints or the input: the driver sends nothing that sets them (it does not switch an input OFF).

### 4.3 `close()`

```python
def close(self) -> None: ...
```

Releases the underlying VISA resource. Idempotent: calling `close()` on an unopened or already-closed instance is a no-op.

The implementation calls `self._adapter.shutdown()` (swallowed on failure; the EA adapters send `SYST:LOCK 0`), then `self._resource.close()`, then resets the internal state slots. Adapter shutdown failures are caught and ignored; a failure of the resource's own `close()` propagates to the caller (the instance is reset anyway; the platform records it as a close failure and goes on).

### 4.4 Platform lifecycle pattern

The generated `test.py` holds one device per declared `eload` equipment id; the platform's device runner (`rules_packager_base.devices`) creates, switches off and closes it as the pack declares. The pattern:

```python
def main(inventory=None, ctx=None):
 # ...
 devices = {}
 eload = None
 try:
 open_devices(ctx, res, devices, INVENTORY) # owned ones: create, connect(), initialize(); held ones adopted
 eload = devices.get('ELOAD')
 # ... step bodies, including eload.set_current(...), eload.set_output(...) ...
 except BaseException as _exc:
 # ...
 finally:
 with stop_signals_ignored():
 _cleanup(ctx, devices, res)
```

`_cleanup` switches each load off — `set_output(channel=<ch>, on=False)` on each channel of its `<ID>_CHANNELS` list, before the power supplies (switch-off order 10 vs 20) — asks a SAFE STATE of one driven by hand, then calls `close()` on every device the run owns. A load the run only adopted (held by a Bench session) is never closed, and is switched off only when the gate `owned or not ctx.keep_state or (res.stopped and ctx.switch_off_on_stop)` holds — `res.stopped` being set by a stop at a failed limit and by `@ABORT`; when the gate is false the cleanup leaves its output state unchanged. The same gate applies to the SAFE STATE question of a load driven by hand (the run owns none).

The variable name `eload` is the lowercased equipment id with all underscores preserved. For `<ID> = "ELOAD_PRIMARY"`, the variable is `eload_primary`.

---

## 5. Per-method specifications

### 5.1 `set_mode`

```python
def set_mode(self, channel: int, mode: str) -> None: ...
```

Ask for the specified channel's operating mode, best effort. **Not called by generated code**: the grammar has no mode step, the setter a step uses (`set_current` / `set_voltage` / `set_power`) selects CC / CV / CP on the load.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. Recorded only: no channel selection is sent. |
| `mode` | str | One of `"CC"`, `"CV"`, `"CP"`, in any case (upper-cased by the driver). Another value raises `ValueError`. |

**Returns** `None`, whether or not the instrument accepted a mode command.

**Raises:**
- `NotConnectedError` if called before `connect()`.
- `ValueError` for a mode outside CC / CV / CP.

Instrument errors are NOT raised: the driver tries `:MODE <mode>`, then `:FUNC <mode>`, then `FUNC <mode>` (through `write_raw`) and stops at the first one accepted; when all three fail it returns silently, relying on the setter. The requested mode is recorded per channel (`_v2_mode_per_channel`).

**Behavior notes:**
- The adapter is not involved: the commands go through the session as raw writes.
- Mode change is non-disruptive to the input ON/OFF state. If the input is on when the mode changes, the load continues sinking — the new mode's setpoint takes effect immediately.

### 5.2 `set_current`

```python
def set_current(self, channel: int, amps: float) -> None: ...
```

Set the channel's CC setpoint.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `amps` | float | CC setpoint in amperes (SI base). The driver coerces with `float(amps)` internally before delegating. |

**Returns** `None` on success.

**Raises:**
- `NotConnectedError` if called before `connect()` (and fails with no adapter bound if called before `initialize()`).
- `ChannelError` for a channel below 1, or other than 1 on the EL 9000 (§7.3).
- `SCPIError` if `check_errors=True` (the constructor default) and the instrument's error queue contains a non-zero entry after the command.
- `pyvisa.errors.VisaIOError` on transport failure.

**Generated call site** (`eload.set_current`):

```python
 if ELOAD_REMOTE:
 eload.set_current(channel=1, amps=4.0)
 else:
 _rb_prompt("<the step's line>", res.log)
```

**Behavior notes:**
- The driver delegates to the bound brand adapter's `set_current(channel, float(amps))`: channel selection (`INST:NSEL <ch>`, falling back to `INST:SEL CH<ch>`; none on the EL 9000) then `SOUR:CURR <amps>`. No read-back.
- The setpoint is recorded by the load even when not in CC mode; switching to CC mode later activates the most-recently-set value. Neither the validator nor the driver makes this an error.

### 5.3 `set_output`

```python
def set_output(self, channel: int, on: bool) -> None: ...
```

Enable or disable the channel's input.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `on` | bool | `True` enables the input (load starts sinking); `False` disables. The driver coerces with `bool(on)` internally. |

**Returns** `None` on success. **Raises** as per §5.2, plus `SCPIError` (`Input state mismatch (asked ON|OFF, the load answers <state>)`) when the read-back answers the other state.

**Generated call site** (`eload.output`):

```python
 if ELOAD_REMOTE:
 eload.set_output(channel=1, on=True)
 else:
 _rb_prompt("<the step's line>", res.log)
```

Generated code keeps no output-state tracker: the cleanup switches off every channel of `<ID>_CHANNELS`, on or not (§4.4).

The adapter selects the channel, sends `INP ON|OFF` (falling back to `LOAD:STAT ON|OFF`), then reads `INP?` back: a load that does not answer carries on, one that answers the other state raises.

**Naming note.** The driver method is `set_output` even though English speakers say "the load's input"; on the wire it is the SCPI input (`INP`). The canonical text uses the method's noun: `Set <ID> CH<ch> output = <ON|OFF>.` (`ELOAD_Text_Procedure_v2.md`, "Verbs and forms").

### 5.4 `set_voltage`

```python
def set_voltage(self, channel: int, volts: float) -> None: ...
```

Set the channel's CV setpoint.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `volts` | float | CV setpoint in volts (SI base). The driver coerces with `float(volts)` internally before delegating. |

**Returns** `None` on success. **Raises** as per §5.2.

**Generated call site** (`eload.set_voltage`):

```python
 if ELOAD_REMOTE:
 eload.set_voltage(channel=1, volts=12.0)
```

**Behavior notes:** Same as `set_current` (§5.2) but for the CV setpoint (`SOUR:VOLT <volts>`). The setpoint is recorded by the load even when not in CV mode; switching to CV mode later activates the most-recently-set value.

### 5.5 `set_power`

```python
def set_power(self, channel: int, watts: float) -> None: ...
```

Set the channel's CP setpoint.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |
| `watts` | float | CP setpoint in watts (SI base). The driver coerces with `float(watts)` internally before delegating. |

**Returns** `None` on success. **Raises** as per §5.2.

**Generated call site** (`eload.set_power`):

```python
 if ELOAD_REMOTE:
 eload.set_power(channel=1, watts=25.0)
```

**Behavior notes:** Same as `set_current` (§5.2) but for the CP setpoint (`SOUR:POW <watts>`).

### 5.6 `get_voltage`

```python
def get_voltage(self, channel: int) -> float: ...
```

Read the measured input voltage.

| Parameter | Type | Notes |
|---|---|---|
| `channel` | int | 1-based channel index. |

**Returns** the measured voltage in volts (SI base) as a float. **Raises** as per §5.2, plus `ValueError` when the reply holds no number.

**Generated call site** (`eload.measure_voltage`):

```python
 if ELOAD_REMOTE:
 record_measurement(results, 1, float(eload.get_voltage(channel=1)), unit='V', res=res)
 else:
 record_measurement(results, 1, read_measurement("<the step's line>", res.log, default_unit='V'), unit='V', res=res)
```

The `float(...)` wrapper is intentional: it guarantees the type at the driver-call boundary.

**Behavior notes:** The driver delegates to the bound brand adapter's `get_voltage(channel)`: channel selection then `MEAS:VOLT?`, the first number of the reply. Mode-independent — works in CC/CV/CP.

### 5.7 `get_current`

```python
def get_current(self, channel: int) -> float: ...
```

Read the measured input current.

**Returns** the measured current in amperes (SI base), from `MEAS:CURR?`. **Raises** as per §5.6.

**Generated call site** (`eload.measure_current`, remote branch):

```python
 record_measurement(results, 2, float(eload.get_current(channel=1)), unit='A', res=res)
```

### 5.8 `get_power`

```python
def get_power(self, channel: int) -> float: ...
```

Read the measured input power.

**Returns** the measured power in watts (SI base), from `MEAS:POW?`. **Raises** as per §5.6.

**Generated call site** (`eload.measure_power`, remote branch):

```python
 record_measurement(results, 3, float(eload.get_power(channel=1)), unit='W', res=res)
```

---

## 6. Manual-mode handling

### 6.1 No driver-side manual mode

Like `PowerSupply` (per `SCPI_PSU_API_Contract_v2.md` §6), the `ElectronicLoad` class has **no driver-side manual mode**. The class always opens the VISA port on `connect()` and always sends SCPI on `set_current()`/`set_output()`/…. There is no `manual_override` constructor parameter.

Manual operation is entirely handled by generated branching: when `<ID>_REMOTE = False`, `test.py` runs the manual branch (`_rb_prompt(...)`, or the helper `read_measurement(...)` for a reading) instead of the driver call, and the platform never creates the `ElectronicLoad` for that id (`open_devices` leaves its `devices` entry `None`). A device driven one way only (its declaration's `drive_modes`) gets that branch alone, with no `if`.

### 6.2 Generated branches

The pattern is fixed:

```python
 if ELOAD_REMOTE:
 eload.set_current(channel=1, amps=4.0)
 else:
 _rb_prompt("<the step's line>", res.log)
```

When `ELOAD_REMOTE = False`, the `eload` variable is `None`, and the `else:` branch fires for every `eload.*` call site in the test. The cleanup's switch-off asks the operator `SAFE STATE: Ensure ELOAD output is OFF.` instead of calling `set_output`.

### 6.3 Why no driver-side manual mode

Same rationale as `PowerSupply` (per `SCPI_PSU_API_Contract_v2.md` §6.3): the labscpi classes were designed assuming the driver always talks to hardware; the generated `if/else` branching subsumes manual-mode use cases with the added benefit that the operator-friendly prompt text is part of `test.py` (operator-readable, version-controlled with the procedure).

---

## 7. Behavioral contracts

### 7.1 Logging

The class does NOT append per-call log lines to a per-test list. It uses Python's `logging` module: a `logger` parameter at construction (default `logging.getLogger(__name__ + ".eload")`), DEBUG-level SCPI trace. `initialize()` logs one INFO line naming the adapter it picked, as `PowerSupply` does (`electronic load: adapter EA_EL9000Adapter (…)`, or `electronic load: generic adapter (maker '…' not known)`).

Same rationale as `PowerSupply` (per `SCPI_PSU_API_Contract_v2.md` §7.1): SCPI traffic is verbose and machine-parseable; the per-test `res.log` is operator-readable and step-grained.

### 7.2 Error handling

- `check_errors=True` (default): every write and every query (except a `SYST:ERR?` query) is followed by reading the error queue (`SYST:ERR?`, up to 16 entries); a non-zero entry raises `SCPIError`. A load that cannot answer `SYST:ERR?` is not checked (the failure is swallowed).
- `wait_opc=True` (default): every write is followed by `*OPC?` blocking until completion. The EL 9000 adapter switches it off at start-up.
- A model adapter raises the module's `NotSupportedError` for an operation its model does not support, worded `"<operation> not supported on this model"`; no adapter of the library raises it today. The facade passes it on unchanged, and `selftest_interface` reports it as not supported, not as a failure. `set_mode` is the exception: it returns silently when no mode command is accepted (§5.1).

Both flags are constructor-controlled and the platform never overrides them.

### 7.3 Single-channel chassis

The EA EL 9000 model adapter (`EA_EL9000Adapter`, chosen for an EA identity whose model matches `EL 9xxx`; the library's `MockLoadResource` identity selects it) is single-channel: its channel selection sends nothing and raises `ChannelError("Single-channel electronic load")` on `ch != 1`. Steps that name `CH2` or higher against such a load fail at runtime on their first method call. Other EA models get the general `EAAdapter`, which selects channels like the generic adapter (`INST:NSEL <ch>`).

The authoring rules (`ELOAD_Text_Procedure_v2.md`, "Equipment line") do not enforce a single-channel rule globally because some bench installations have multi-bay loads under one VISA session. The bench owner is responsible for matching the channels the procedure's steps name to the installed chassis's channel count.

### 7.4 Thread safety

The class is **not** thread-safe. A single `ElectronicLoad` instance MUST NOT be used from more than one thread concurrently.

### 7.5 Reentrancy

`connect()`, `initialize()`, `close()`, `set_current()`, `set_output()` and the other op methods are NOT safe to call recursively from a signal handler.

---

## 8. Multi-instance naming

When a procedure declares two or more `eload` equipment ids, the platform creates one `ElectronicLoad` instance per id, and `test.py` has module-level constants and a local variable per id.

### 8.1 Worked example

For:

```
## Equipment
ELOAD_PRIMARY : eload channels=[1]
ELOAD_AUX : eload channels=[1]
```

with inventory:

```json
{
 "ELOAD_PRIMARY": {"type": "eload", "visa": "ASRL4::INSTR", "timeout_ms": 5000, "remote": true},
 "ELOAD_AUX": {"type": "eload", "visa": "ASRL6::INSTR", "timeout_ms": 5000, "remote": true}
}
```

`test.py` has the constants (one per declared setting, in the declaration's order, then the drive mode) and the inventory over them:

```python
ELOAD_PRIMARY_VISA = 'ASRL4::INSTR'
ELOAD_PRIMARY_TIMEOUT_MS = 5000
ELOAD_PRIMARY_CHANNELS = [1]
ELOAD_PRIMARY_REMOTE = True
ELOAD_AUX_VISA = 'ASRL6::INSTR'
ELOAD_AUX_TIMEOUT_MS = 5000
ELOAD_AUX_CHANNELS = [1]
ELOAD_AUX_REMOTE = True

INVENTORY = {
 "ELOAD_PRIMARY": {"pack": "labscpi_pack", "type": "eload", "remote": ELOAD_PRIMARY_REMOTE, "visa": ELOAD_PRIMARY_VISA, "timeout_ms": ELOAD_PRIMARY_TIMEOUT_MS, "channels": ELOAD_PRIMARY_CHANNELS},
 "ELOAD_AUX": {"pack": "labscpi_pack", "type": "eload", "remote": ELOAD_AUX_REMOTE, "visa": ELOAD_AUX_VISA, "timeout_ms": ELOAD_AUX_TIMEOUT_MS, "channels": ELOAD_AUX_CHANNELS},
}
```

and the bring-up, inside `main()`'s `try:`:

```python
open_devices(ctx, res, devices, INVENTORY)
eload_primary = devices.get('ELOAD_PRIMARY')
eload_aux = devices.get('ELOAD_AUX')
```

The two instances are independent: separate VISA sessions, separate brand adapters, separate timeouts.

### 8.2 Local variable name derivation

The local variable name is the lowercased equipment id with underscores preserved:

| Equipment id | Local variable |
|---|---|
| `ELOAD` | `eload` |
| `ELOAD_PRIMARY` | `eload_primary` |
| `ELOAD_AUX` | `eload_aux` |

The derivation is `<id>.lower()` with every non-word character turned into `_` (an id not starting with a letter gets a leading `_`, a Python keyword a trailing one); the constants' prefix is the same name upper-cased.

### 8.3 Channels of one chassis

One `<ID>` is one physical load, whatever its channel count: every step names its channel (`channel=<n>` in the call), and one `ElectronicLoad` instance drives all of them through one VISA session (per `SCPI_PSU_API_Contract_v2.md` §8.3).

---

## 9. Error semantics summary

| Method | Raises | Notes |
|---|---|---|
| `__init__` | none | Pure constructor; never raises. |
| `connect` | `pyvisa.errors.VisaIOError` | Raises on address-resolution failure. Without pyvisa the module does not import (`ImportError`). |
| `initialize` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError` | Raises if `connect()` was not called, `*IDN?` fails, or the EA start-up (`SYST:LOCK 1`) fails. |
| `close` | the resource's own close error | Adapter shutdown failures swallowed; idempotent. |
| `set_timeout` | `NotConnectedError` | Before `connect()`. |
| `set_mode` | `NotConnectedError`, `ValueError` | Instrument errors swallowed (§5.1). |
| `set_current`, `set_voltage`, `set_power` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ChannelError` | `ChannelError` from a channel below 1 or the single-channel EL 9000. |
| `set_output` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ChannelError` | `SCPIError` also on a read-back of the other state. |
| `get_voltage`, `get_current`, `get_power` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError`, `ChannelError`, `ValueError` | `ValueError`: no number in the reply. |
| `write_raw`, `query_raw` | `NotConnectedError`, `SCPIError`, `pyvisa.errors.VisaIOError` | |

Before `initialize()` a connected instance has no adapter: an op method fails its internal check (`AssertionError`). The run's `except BaseException` handler catches every exception type listed above; the platform's cleanup attempts every switch-off and every `close()` itself, recording a failure and going on.

---

## 10. Bijection notes

### 10.1 The driver is on the code-side only

The methods specified here appear only in the generated `test.py` and the pack's device declaration. Canonical text and JSON never name `ElectronicLoad` or its methods.

### 10.2 No code-to-JSON recognition

The direction is one way: the procedure (text ⇄ JSON) generates `test.py`. Nothing reads a `test.py` back into JSON, so no AST pattern of a call is part of this contract. The driver wiring check (§2.1) is what runs the generated calls against the class.

### 10.3 Method-name ABI

Renaming any of the names in §2 is a v3.0.0 event because:

1. The pack's code generation (`eload_codegen.py`) writes the names and their keyword arguments into every generated `test.py`.
2. The pack's device declaration (`rules_index.json`, `devices.eload`) names `ElectronicLoad`, `connect`, `initialize`, `set_output`, `close`, `set_timeout`, `query_raw` and `write_raw`.
3. `ELOAD_Text_Procedure_v2.md`'s "Verbs and forms" table names each method.
4. Existing `test.py` files are not regenerated by the Bench: they keep calling the old names.

Adding new methods to the class does not break anything; renaming is a coordinated change of those files plus a doc-version bump.

### 10.4 What about the wider class API?

The class exposes `set_mode`, `selftest_interface` and `is_connected` for developer use; generated code does not call them (the Bench's equipment self-test runs `selftest_interface`). The wider class API is otherwise stable.

---

## 12. Cross-references

- `ELOAD_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1) — the authoring rules for the canonical text; its "Verbs and forms" table maps each step form to the method it calls.
- Sibling: `SCPI_PSU_API_Contract_v2.md` — the parallel API contract for the `psu` type; §2.2 discusses the `set_current` method-name overlap.
- Sibling: `SCPI_Oscilloscope_API_Contract_v2.md` — the parallel API contract for the `scope` type.
- Legacy: `labscpi_ELOAD_CODEGEN_client_usage.md` v1.x — the predecessor doc this one replaces.

---

## 13. Conformance summary

A `labscpi` installation conforms to this contract iff:

1. The class `labscpi.ElectronicLoad` (also `labscpi.eload_scpi.ElectronicLoad`) exists and is importable.
2. Its constructor signature matches §3.1 exactly.
3. Each method in §2 is exposed at the documented name with the documented signature.
4. `connect()` opens the VISA session; `initialize()` issues `*IDN?`, binds a brand adapter and runs its start-up; `close()` releases the session idempotently.
5. `set_current`, `set_output` (and the other op methods) raise `NotConnectedError` when called before `connect()`; otherwise they delegate to the brand adapter and surface SCPI errors as `SCPIError`.
6. The constructor is pure (no I/O when `defer_init_io=True`).
7. The class does not introduce a driver-side `manual_override` parameter (per §6.1).
8. Method names listed in §2 are not shadowed by future v2.x.y additions.

The validator does not directly check (1)–(8); they are enforced by the library's own tests under `tests/` and the pack's driver wiring check (§2.1). A procedure pinned to `labscpi@2.0.0` whose installed wheel fails any of the above is a packaging bug, not a procedure bug.
