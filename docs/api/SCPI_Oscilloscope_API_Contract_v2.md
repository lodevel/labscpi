---
doc_id: scpi-oscilloscope-api-contract-v2
title: SCPI Oscilloscope — Driver API Contract
type: api_contract
domain: bijective_procedures
language: en
version: "2.0.0"
status: current
audience: [validator, codegen, test, llm]
package: labscpi
class_name: Oscilloscope
facade_module: labscpi.oscilloscope_scpi
transports: [TCPIP, USB, GPIB]
default_timeout_ms: 5000
related:
 - bijective-procedure-spec-v2
 - procedure-json-schema-v2
 - equipment-and-inventory-v2
 - helpers-api-contract-v2
 - lifecycle-and-cleanup-v2
description: "Specifies the public API of the Oscilloscope driver class: constructor signature, lifecycle, the methods the labscpi pack's generated code and device declaration call (§2), the underlying labscpi methods the v2 wrappers delegate to, logging behavior, multi-instance naming, and the v2 stability promise."
---

# SCPI Oscilloscope — Driver API Contract

This document specifies the **stable public API** of the `Oscilloscope` class shipped by the `labscpi` package, as consumed by the labscpi pack for v2.0.0 `scope.*` ops. The pack declares how the platform creates, opens, resets and closes an instance (its `rules_index.json` `devices.scope`), and its code generation (`scope_codegen.py`) emits calls to a fixed set of methods on it. The signatures listed here are part of the v2.0.0 driver API contract: any incompatible change requires bumping the pack version (`labscpi@2.1.0` or higher) and re-pinning every procedure's `meta.labscpi_pack` field.

This is a **contract** document, not an implementation guide. The implementation lives in `labscpi.oscilloscope.facade.Oscilloscope` and is exercised by the library's tests under `tests/`. The implementation MAY change freely within the v2.x series provided the contract here continues to hold.

> **Scope of this contract.** Only the methods the pack calls are part of the v2.0.0 API contract (§2). The class exposes a wider developer API (readbacks such as `get_channel_scale` / `get_trigger_sweep` / `get_trigger_status`, `set_math_source`, `set_math_operator`, `screenshot_png`, `force_acquisition_stop`, `selftest_interface`, etc.) that generated code does not call. Those methods may evolve at the implementer's discretion within v2.x; this doc neither pins nor versions them.

> **Note on the wrapper layer.** `enable_measurement`, `read_measurement`, `save_screenshot`, `wait_acquisition_complete` and `force_acquisition_stop` are thin wrappers defined on the class itself (`facade.py`, "v2.0.0 bijective spec wrapper methods") over `enable_measure`, `get_measure`, `screenshot_png`, `wait_for_single_acq_complete` and `stop` respectively. §2.2 and §5 cross-reference the underlying method per wrapper.

---

## 1. Module location and imports

### 1.1 Class location

The class is importable from three paths, all the same object:

```python
from labscpi import Oscilloscope                     # what the pack's device declaration names
from labscpi.oscilloscope import Oscilloscope
from labscpi.oscilloscope_scpi import Oscilloscope   # compatibility shim
```

The pack's device declaration names the driver as `{"module": "labscpi", "call": "Oscilloscope"}`; the platform's device runner (`rules_packager_base.devices`) imports it from there. Generated `test.py` files contain no import of the class.

### 1.2 Internal module structure (informational)

The class is defined in `labscpi.oscilloscope.facade` as one of three brand-agnostic SCPI driver façades in the `labscpi` package; `labscpi.oscilloscope_scpi` only re-exports the package's public API. The class delegates to brand and model adapters selected at `initialize()` time from `*IDN?`: `RigolScope` (models `RigolMSO2k4k`, `RigolDS1000Z`), `KeysightScope` (model `KeysightSingleMath`), `RohdeSchwarzScope`, and the generic `BaseAdapter` for any other maker.

The package `__init__` (`labscpi/__init__.py`) re-exports `Oscilloscope` with `Measure`, `ChannelUnit`, `TriggerSweepMode` and `MathOperator`.

### 1.3 Pack version coupling

The class ships in `labscpi` 2.0.x (since `labscpi@2.0.0`).

### 1.4 Stability promise

For the lifetime of v2.0.0 of this pack:

- No method signature listed in §2 may be removed or have its parameter list narrowed.
- No method may change its return type.
- New keyword-only parameters MAY be added with safe defaults (additive change).
- Method names listed in §2 are reserved.

Breaking signature changes are MAJOR-version events.

### 1.5 What this doc does NOT cover

- The canonical text grammar that maps procedure steps to method calls. See `SCPI_Oscilloscope_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1), "Step syntax overview" and the per-op sections after it.
- The substitution rules that turn inventory entries into module-level constants. 
- The lifecycle scaffolding. 
- The per-op AST template registry.
- The `scope.measure` ⇄ unit map for `read_measurement` defaults — see `SCPI_Oscilloscope_Text_Procedure_v2.md`, "Closed list of `<english_kind>` values" (each kind's quantity) and "Units".
- The wider labscpi `Oscilloscope` developer API (readbacks, `set_math_source`, `set_math_operator`, `screenshot_png`, `force_acquisition_stop`, `selftest_interface`, etc.). Out of scope.

---

## 2. Class API summary

The public surface of `labscpi.Oscilloscope` the pack calls in v2.0.0 — its device declaration (create, open, reset, set_timeout, raw, identify, close) and its generated code. Where the Purpose column names "Grammar", those are the values the procedure grammar writes; the driver accepts more where said.

| Entry point | Signature | Purpose |
|---|---|---|
| `__init__` | `(visa_address, *, timeout_ms=5000, check_errors=True, wait_opc=True, logger=None, rm=None, retries=10, retry_delay=0.1, defer_init_io=True)` | Construct an instance bound to one VISA resource. No I/O. |
| `connect` | `() -> None` | Open the VISA session against `visa_address`, retrying a failed attempt up to `retries` times. |
| `initialize` | `() -> None` | Identify the instrument and bind a brand adapter. |
| `set_timeout` | `(timeout_ms: int) -> None` | Retarget the VISA I/O timeout (declaration `set_timeout`). Works connected or not; a negative or bool value raises `ValueError`. |
| `single` | `() -> None` | Arm a single acquisition. Maps `scope.arm`. |
| `wait_acquisition_complete` | `(timeout_ms: int = 10000) -> None` | Block until the armed single acquisition has triggered; raise `RuntimeError` on timeout. Maps `scope.acquire` (no forcing), and the wait after the forced trigger. |
| `wait_for_single_acq_complete` | `(timeout_ms: int = 10000) -> bool` | The same wait, answering `False` on timeout instead of raising. Maps `scope.acquire` with `force_on_timeout: "yes"`: `False` logs the forced trigger, then `force_trigger()` and `wait_acquisition_complete(...)`. |
| `acquire` | `(timeout_ms: int = 10000, force_on_timeout: bool = False) -> bool` | `scope.acquire` in one call: the calls above without the log line, answering `True` when a trigger was forced (§5.3). Not emitted by today's generated code. |
| `enable_measurement` | `(ref: int \| str, kind: str \| Measure, source_channel: str, source_channel_2: str \| None = None) -> None` | Arm a measurement (kind, channel[, channel_2]) under a `{ref}` slot. Maps the first call of `scope.measure`. `source_channel_2` carries the second channel of the dual-source (edge-locked delay/phase) kinds. |
| `read_measurement` | `(ref: int \| str) -> float` | Read the value for the previously-enabled `{ref}`. Maps the second call of `scope.measure`. |
| `save_screenshot` | `(filename: str, label: str \| None = None) -> None` | Capture a screenshot and write it to `filename` (relative to cwd). Maps `scope.screenshot`. |
| `close` | `() -> None` | Release the VISA session. Idempotent. |
| `set_channel_scale` | `(ch: int, v_per_div: float, *, math: bool = False) -> None` | Maps `scope.configure_channel.scale_v_per_div`. `math=True`: math channel `ch` (`channel_type` math). |
| `set_channel_offset` | `(ch: int, volts: float, *, math: bool = False) -> None` | Maps `scope.configure_channel.offset_v`. `math=True`: math channel `ch`. The offset is the voltage at the screen centre on every model (a model whose own offset moves the trace, Rigol, has its sign flipped). |
| `set_channel_coupling` | `(ch: int, mode: str) -> None` | Maps `scope.configure_channel.coupling`. Grammar: AC, DC, GND; the driver sends any mode upper-cased. Analog channels only (no `math`). |
| `set_channel_enabled` | `(ch: int, on: bool, *, math: bool = False) -> None` | Maps `scope.configure_channel.enabled`: a channel, analog or math, is shown or hidden only when the line writes `enabled` (a math channel just defined is not shown by default). `math=True`: math channel `ch`. |
| `set_channel_units` | `(ch: int, unit: ChannelUnit \| str) -> None` | Maps `scope.configure_channel.units`. Grammar: V, A; the driver also takes `VOLT`, `AMP` (any case) and `ChannelUnit`; anything else raises `NotSupportedError`. |
| `set_probe_attenuation` | `(ch: int, factor: float) -> None` | Maps `scope.configure_channel.probe_attenuation`. Rigol accepts only 0.01, 0.02, 0.05 … 1000 (1-2-5 steps); another factor raises `ValueError`. |
| `set_probe_sensitivity` | `(ch: int, v_per_a: float) -> None` | Maps `scope.configure_channel.probe_sensitivity_v_per_a`. Written as the attenuation `1 / v_per_a`. |
| `set_time_scale` | `(sec_per_div: float) -> None` | Maps `scope.configure_timebase.time_scale_s_per_div`. |
| `set_time_position` | `(sec: float) -> None` | Maps `scope.configure_timebase.time_position_s`. |
| `set_trigger` | `(*, edge_src: str, level: float \| None = None, slope: str \| None = None) -> None` | Maps `scope.configure_trigger` core. edge_src is `CHAN<n>`, `MATH<n>` or `EXT` (other text is sent as given). slope in driver tokens {POS, NEG, BOTH} (a `TriggerSlope` member works too, though the facade annotates `str`; grammar rising / falling / either); Rigol sends `RFAL` for BOTH, R&S `EITHer`; another slope raises `NotSupportedError`. A `level` / `slope` left out (None) is not written; the scope keeps its own. |
| `set_trigger_sweep` | `(mode: TriggerSweepMode \| str) -> None` | Maps `scope.configure_trigger.sweep`. mode in driver tokens {AUTO, NORM, SINGLE} (`TriggerSweepMode`); another mode raises `NotSupportedError`. The sweep is read back after it is set. |
| `set_math_function` | `(math: int, op: MathOperator \| str, src_a: str, src_b: str) -> None` | Maps `scope.configure_channel.operation` + `operand_a/b` (math channel). Grammar: ADD, SUBTRACT, MULTIPLY, DIVIDE; the driver takes every `MathOperator` token (§5.7). Sources `CHAN<n>` or `MATH<n>`. Each model spells it (operation + sources, or an expression). |
| `run` | `() -> None` | Maps `scope.run`. |
| `stop` | `() -> None` | Maps `scope.stop`. |
| `force_trigger` | `() -> None` | Maps `scope.force_trigger`, and the forced trigger of `scope.acquire`. |
| `enable_measure_stats` | `(on: bool = True) -> None` | Maps `scope.enable_measure_stats`. |
| `clear_measure_stats` | `() -> None` | Maps `scope.clear_measure_stats`. |
| `clear_measures` | `() -> None` | Maps `scope.clear_measures`. |
| `measure_stats` | `(kind: Measure \| str, src: str = "CHAN1") -> dict` | Maps `scope.measure_stats`. Returns `{MEAN, MIN, MAX, STD}` floats; generated code keeps the one stat the step names. |
| `clear_io` | `() -> None` | Maps `scope.clear_io`. VISA-level clear + buffer flush + residual-output drain + `*CLS` + error-queue drain. |
| `reset` | `(opc_timeout_ms: int = 8000) -> None` | Maps `scope.reset`, and the declaration's `reset` the platform runs after opening the scope. Called without args. |
| `menu_off` | `() -> None` | Maps `scope.menu_off`. |
| `autoscale_channel` | `(ch: int, *, math: bool = False, max_iters: int = 20) -> tuple[float, float]` | Maps `scope.autoscale_channel`. Returns (final V/div, voltage at the screen centre). |
| `write_raw` | `(cmd: str) -> None` | Maps `scope.write_raw`, and the declaration's raw write. |
| `query_raw` | `(cmd: str) -> str` | Maps `scope.query_raw`, the declaration's raw query and `identify` (`*IDN?`). |

Generated code does NOT emit any other method name on an `Oscilloscope` instance. Generated calls pass every argument by keyword (`ch=`, `v_per_div=`, `ref=`, `timeout_ms=`, `filename=`, `cmd=` …); the declaration passes `visa_address` and `set_timeout`'s value positionally.

### 2.1 Wiring check

There is no code-to-JSON inspector: `test.py` is generated from the procedure, one way. What holds the names and signatures of §2 to the class is the pack's driver wiring check (`rules_packager_base.pack_driver_check`): it runs each step's generated calls, and the declaration's create / open / reset / set_timeout / raw / identify / close calls, against a stand-in bound to the real class's signatures, and reports a call to a method the class does not have or with arguments its signature refuses.

### 2.2 Mapping to the underlying labscpi class

The v2 wrappers delegate to these methods of the same class:

| Contract name | Underlying labscpi method | Mapping notes |
|---|---|---|
| `single` | `single()` | Direct one-to-one. |
| `wait_acquisition_complete(timeout_ms=...)` | `wait_for_single_acq_complete(timeout_ms=...) -> bool` | Underlying returns `bool`; the wrapper raises `RuntimeError` on `False`, which ends the run as an ERROR. The forced path of `scope.acquire` calls the underlying method itself. |
| `force_acquisition_stop()` | `stop()` | Underlying SCPI is `:STOP`. Not called by generated code (`scope.stop` calls `stop()`). |
| `enable_measurement(ref, kind, source_channel, source_channel_2=None)` | `enable_measure(kind, src=source_channel, src2=source_channel_2)` | Underlying ignores `ref`; the wrapper records the (kind, src, src2) tuple under `str(ref)` for later read. |
| `read_measurement(ref)` | `get_measure(kind, src=source_channel, src2=source_channel_2) -> float` | Underlying re-issues the SCPI query each call; the wrapper resolves `ref` to the previously-recorded (kind, src, src2) tuple and delegates. |
| `save_screenshot(filename, label=None)` | `screenshot_png() -> bytes` | Underlying returns raw PNG bytes; the wrapper writes them to `filename` and discards `label` (generated code records the evidence with `res.add_evidence(...)`). |
| `close` | `close()` | Direct one-to-one. |
| `connect`, `initialize` | identical | Direct one-to-one. |

The wrappers are methods of `labscpi.oscilloscope.facade.Oscilloscope` itself. The names in §2 are the contract.

---

## 3. Constructor

### 3.1 Signature

```python
def __init__(
 self,
 visa_address: str,
 *,
 timeout_ms: int = 5000,
 check_errors: bool = True,
 wait_opc: bool = True,
 logger: Optional[logging.Logger] = None,
 rm: Optional["pyvisa.ResourceManager"] = None,
 retries: int = 10,
 retry_delay: float = 0.1,
 defer_init_io: bool = True,
) -> None: ...
```

### 3.2 Parameters

| Parameter | Type | Required? | Default | Notes |
|---|---|---|---|---|
| `visa_address` | str | yes | — | IVI-VISA resource string. Most scopes use `TCPIP[<board>]::<host>::INSTR`. |
| `timeout_ms` | int | no | `5000` | VISA I/O timeout per call, in milliseconds. The platform passes the device's `timeout_ms` setting (`<ID>_TIMEOUT_MS` in `test.py`; the pack's default for a scope is `3000`). The class default `5000` (`PowerSupply`/`ElectronicLoad`: `3000`) applies only to a caller that leaves it out. |
| `check_errors` | bool | no | `True` | Read the error queue (`SYST:ERR?`) after every write and every query; a non-zero entry raises `SCPIError`. The platform does NOT pass this; takes the default. |
| `wait_opc` | bool | no | `True` | Block on `*OPC?` after every write. The platform does NOT pass this; takes the default. |
| `logger` | `logging.Logger \| None` | no | `None` | Optional Python logger. The platform does NOT pass this. |
| `rm` | `pyvisa.ResourceManager \| None` | no | `None` | Optional pre-built ResourceManager. The platform does NOT pass this. |
| `retries` | int | no | `10` | Number of extra `connect()` attempts after a failed one (any failure): `retries + 1` attempts in all. The platform does NOT pass this; takes the default. |
| `retry_delay` | float | no | `0.1` | Delay in seconds between connect attempts. The platform does NOT pass this. |
| `defer_init_io` | bool | no | `True` | When `True`, the constructor and `connect()` perform no `*IDN?` / adapter-bind I/O; the caller MUST invoke `initialize()` explicitly. The platform's bring-up always uses the default. |

The constructor signature is wider than the PSU/ELOAD constructors (it adds `retries` and `retry_delay`) because scopes are commonly mounted on lab Ethernet and transient resource-not-found errors are routine. The retry loop is in `connect()`, not in per-method calls.

### 3.3 Constructor side effects

The constructor is **pure**: it records arguments on `self`, allocates internal state slots, and returns. No VISA library is touched, no port is opened, no I/O is performed.

The constructor never raises at the platform's call site.

### 3.4 Platform call site
The pack's device declaration (`rules_index.json`, `devices.scope`) says how an instance is made and opened:

```json
"driver": {"module": "labscpi", "call": "Oscilloscope"},
"create": {"args": ["$visa"], "kwargs": {"timeout_ms": "$timeout_ms"}},
"open": [{"call": "connect"}, {"call": "initialize"}],
"reset": [{"call": "reset"}],
"close": [{"call": "close"}]
```

At the start of a run, `test.py` calls `open_devices(ctx, res, devices, INVENTORY)`; for each scope driven remotely that the run owns it does the equivalent of:

```python
scope = Oscilloscope(SCOPE_VISA, timeout_ms=SCOPE_TIMEOUT_MS)
scope.connect()
scope.initialize()
scope.reset()
```

`visa_address` is passed positionally and `timeout_ms` by keyword. No other constructor parameters are passed. A scope driven by hand (`SCOPE_REMOTE = False`) is not created. A scope the run does not own — one a Bench session already holds (`ctx.devices`) or an inventory `instance` — is adopted as it is: not created, opened or reset, and not closed at the end.

---

## 4. Lifecycle

### 4.1 `connect()`

```python
def connect(self) -> None: ...
```

Opens the VISA session against `self.address` (terminations `\n`, VISA timeout `timeout_ms`). A failed attempt — any exception — is retried up to `self._retries` times, sleeping `self._retry_delay` seconds between attempts; a resource the failed attempt opened is closed first. On `VI_ERROR_RSRC_NFOUND` the instance also drops its ResourceManager reference so the next attempt fetches one anew (it does not close it: pyvisa shares one ResourceManager per backend with every other open instrument). Idempotent on a connected instance (returns immediately).

On `pyvisa` not installed: the facade module itself does not import (`ImportError`), before any `connect()`.
After `retries + 1` failed attempts: raises `ScopeError` carrying the last underlying error as `__cause__`.

When `defer_init_io=False`, `connect()` additionally calls `initialize()` before returning. The default `defer_init_io=True` keeps the two calls separate.

### 4.2 `initialize()`

```python
def initialize(self) -> None: ...
```

Issues `*IDN?`, stores the reply in `self.identity`, picks the adapter (`pick_adapter`: the brand on the IDN's vendor field, then that brand's model adapters on its model field — Rigol DS/MSO1000Z and DS/MSO2000/4000, Keysight one-math 2000 X / 3000 X; any other maker gets the generic `BaseAdapter`), and binds it to `self._adapter`. The adapter handles the SCPI dialect for that vendor (an average is `:MEAS:ITEM? VAVG,CHAN1` on a Rigol, `:MEASure:VAV? CHAN1` on a Keysight, a measurement place's `:MEASurement<m>:RESult?` on an R&S, etc.).

On `not self._connected`: raises `NotConnectedError`.

The call is idempotent: once an adapter and an identity are bound it returns immediately.

`initialize()` sends only `*IDN?` (with the session's usual `SYST:ERR?` check) and does NOT change the instrument's state: channels, coupling, timebase, trigger and measurements are as they were before the call. The scope adapters have no start-up step. It logs one INFO line naming the adapter (§7.1). (The platform's bring-up does reset the scope right after, through the declaration's `reset`: §3.4.)

### 4.3 `close()`

```python
def close(self) -> None: ...
```

Releases the underlying VISA resource. Idempotent: calling `close()` on an unopened or already-closed instance is a no-op.

The implementation calls `self._resource.close()` and resets the session, the adapter and the connected flag. Unlike `PowerSupply.close()`, the scope close does NOT call an adapter-side `shutdown()` (the brand adapters don't expose one); the SCPI session simply terminates. The measurement registry (§7.6) is kept.

A failure of the resource's own `close()` propagates to the caller; the instance is reset to its closed state anyway.

### 4.4 Platform lifecycle pattern

The generated `test.py` holds one device per declared `scope` equipment id; the platform's device runner (`rules_packager_base.devices`) creates and closes it as the pack declares. The pattern:

```python
def main(inventory=None, ctx=None):
 # ...
 devices = {}
 scope = None
 try:
 open_devices(ctx, res, devices, INVENTORY) # owned ones: create, connect(), initialize(), reset(); held ones adopted
 scope = devices.get('SCOPE')
 # ... step bodies, including scope.single(), scope.wait_acquisition_complete(...), scope.enable_measurement(...), scope.read_measurement(...), scope.save_screenshot(...) ...
 except BaseException as _exc:
 # ...
 finally:
 with stop_signals_ignored():
 _cleanup(ctx, devices, res) # switch-off (none for a scope), then close() of every owned device
```

The variable name `scope` is the lowercased equipment id. For `<ID> = "SCOPE_PRIMARY"`, the variable is `scope_primary`.

---

## 5. Per-method specifications

### 5.1 `single`

```python
def single(self) -> None: ...
```

Arm a single acquisition. The scope transitions to "single-armed, waiting for trigger." When the trigger fires, the scope captures one frame and stops.

**Returns** `None` on success.

**Raises:**
- `NotConnectedError` if called before `connect()` (and fails with no adapter bound if called before `initialize()`).
- `SCPIError` if `check_errors=True` and the instrument's error queue contains a non-zero entry after the command (§7.2).
- `NotSupportedError` when the instrument answers a failed command with an unsupported-command error (§7.2).
- `pyvisa.errors.VisaIOError` on transport failure.

**Generated call site** (`scope.arm`):

```python
 if SCOPE_REMOTE:
 scope.single()
 else:
 _rb_prompt("<the step's line>", res.log)
```

**Underlying labscpi.** Direct: the labscpi class exposes `single()` already. Every adapter sends `:SING` without the `*OPC?` wait (the acquisition completes only on a trigger), then reads the trigger status once to clear it.

### 5.2 `wait_acquisition_complete`

```python
def wait_acquisition_complete(self, timeout_ms: int = 10000) -> None: ...
```

Block until the most recently armed single acquisition has triggered. Checks the adapter's trigger status at once, then every ~10 ms until it reports a trigger or `timeout_ms` elapses. The status is the adapter's `TRIG_STATUS_QUERY`: `:TER?` (answers 1 once a trigger occurred, and clears) by default, `:TRIG:STAT?` reading `STOP` on a Rigol, `:ACQuire:STATe?` reading `COMPlete` on an R&S.

| Parameter | Type | Notes |
|---|---|---|
| `timeout_ms` | int | Maximum time to wait, in milliseconds (default `10000`). Generated code passes it by keyword: the step's timeout in ms as an integer literal, or `int(round(<value in s> * 1000))` for a `${...}` timeout. |

**Returns** `None` on success (acquisition completed within timeout).

**Raises:**
- `RuntimeError` (`wait_acquisition_complete: timed out after <timeout_ms> ms`) if `timeout_ms` elapses without a trigger. Generated code catches nothing: the run ends as an ERROR.
- `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` as per §5.1.

**Generated call site** (`scope.acquire`, `force_on_timeout` not `"yes"`):

```python
 if SCOPE_REMOTE:
 scope.wait_acquisition_complete(timeout_ms=10000)
 else:
 _rb_prompt("<the step's line>", res.log)
```

**Underlying labscpi.** The labscpi class exposes `wait_for_single_acq_complete(timeout_ms=10000) -> bool` (§5.3). The wrapper turns its `False` return into the `RuntimeError` raise.

### 5.3 `wait_for_single_acq_complete`, `acquire` and `force_acquisition_stop`

```python
def wait_for_single_acq_complete(self, timeout_ms: int = 10000) -> bool: ...
def acquire(self, timeout_ms: int = 10000, force_on_timeout: bool = False) -> bool: ...
def force_acquisition_stop(self) -> None: ...
```

`wait_for_single_acq_complete` is the wait of §5.2 answering `True` on a trigger and `False` on the timeout; an error still raises. It is what `scope.acquire` with `force_on_timeout: "yes"` calls, so only the timeout forces a trigger:

```python
 if SCOPE_REMOTE:
 if not scope.wait_for_single_acq_complete(timeout_ms=10000):
 res.log.append("SCOPE: no trigger within 10000 ms, trigger forced")
 scope.force_trigger()
 scope.wait_acquisition_complete(timeout_ms=10000)
 else:
 _rb_prompt("<the step's line>", res.log)
```

`acquire(timeout_ms=..., force_on_timeout=...)` makes the same calls in one: with `force_on_timeout=False`, `wait_acquisition_complete(timeout_ms=...)` (its `RuntimeError` on the timeout); with `True`, the forced path above without the log line. **Returns** `True` when the trigger was forced, `False` otherwise. **Raises** as the calls it makes. Generated code does not call it today.

`force_acquisition_stop()` is an alias of `stop()` (`:STOP`): the scope stops and keeps the frame it has. Generated code does not call it (the forced path forces a trigger instead; `scope.stop` calls `stop()`). **Returns** `None`. **Raises** as per §5.1.

### 5.4 `enable_measurement`

```python
def enable_measurement(self, ref: int | str, kind: str | Measure, source_channel: str, source_channel_2: str | None = None) -> None: ...
```

Arm a measurement of `kind` on `source_channel` (plus `source_channel_2` for dual-source kinds), recording it under the `ref` slot so a subsequent `read_measurement(ref)` returns its value.

| Parameter | Type | Notes |
|---|---|---|
| `ref` | int \| str | The measurement id this binds: a number (`{3}`) or a name (`{Vout}`, `{Vrail[3]}`). Stored as `str(ref)`, so `3` and `"3"` are the same ref. Used by `read_measurement(ref)` to identify which (kind, channel[, channel_2]) to query. |
| `kind` | str \| `Measure` | One of the 23 `Measure` tokens (§5.7): `VPP`, `VMAX`, `VMIN`, `TOP`, `BASE`, `AVG`, `RMS`, `FREQ`, `PERIOD`, `RISE`, `FALL`, `PDUTY`, `NDUTY`, `PWID`, `NWID`, `RR_DELAY`, `RF_DELAY`, `FR_DELAY`, `FF_DELAY`, `RR_PHASE`, `RF_PHASE`, `FR_PHASE`, `FF_PHASE` (any case). Bare `DELAY` / `PHASE` are not tokens: they raise `NotSupportedError` (`unknown measure kind`). The 8 edge-locked variants use Rigol-native SCPI tokens (`RRDelay`/.../`FFPHase`) as the cross-vendor default; Keysight sends all four delays as `DELay` and all four phases as `PHASe`, R&S all delays as `DEL` (with `:DELay:SLOPe` set from the two edges) and all phases as `PHASe`. First letter = source-1 edge, second = source-2 edge (R=rising, F=falling). |
| `source_channel` | str | `CHAN<n>` or `MATH<n>` (any n >= 1). The adapter turns it into its own token (e.g. Keysight `FUNCtion<n>` for `MATH<n>`, R&S `CH<n>` / `MA<n>`, bare `MATH` on a one-math model); other text is sent as given. For dual-source kinds, this is the primary / source-1 channel. |
| `source_channel_2` | str \| None | The second channel of a dual-source (edge-locked) kind. Generated code always passes it for the eight edge-locked kinds. Left out with one of those kinds, the generic / Rigol / Keysight adapters use `CHAN2` (the kinds listed in `MEAS_SIGNATURES`): generic / Rigol `:MEAS:ITEM RRDelay,CHAN1,CHAN2`, Keysight `:MEASure:DELay CHAN1,CHAN2`. R&S supplies no default: its measurement place's `:SOURce` is `CH1` alone, and the reading is the instrument's answer to that. Given with a single-source kind, the two-source command form is sent (the driver does not refuse it; the grammar never writes it). Same forms as `source_channel`. |

**Returns** `None` on success. **Raises** as per §5.1, plus `NotSupportedError` for an unknown kind or when the instrument accepts none of the adapter's command forms.

**Generated call site** (`scope.measure`):

```python
 if SCOPE_REMOTE:
 scope.enable_measurement(ref=1, kind='AVG', source_channel='CHAN1')
 record_measurement(results, 1, float(scope.read_measurement(ref=1)), unit='V', res=res)
 # Dual-source example:
 scope.enable_measurement(ref=2, kind='RR_DELAY', source_channel='CHAN1', source_channel_2='CHAN2')
```

**Underlying labscpi.** The labscpi class exposes `enable_measure(kind, src="CHAN1", src2=None)`. The generic adapter tries `:MEAS:ITEM <token>,<src>[,<src2>]`, then `:MEAS:<token> <src>[,<src2>]`, then `:MEAS:<token> <src>[,<src2>],DEF,DEF`, and keeps the first the instrument accepts (Rigol inherits this with its own tokens, e.g. `:MEAS:ITEM VAVG,CHAN1`); Keysight sends `:MEASure:<token> <src>[,<src2>]`; R&S sets up one of its eight measurement places (`:MEASurement<m>:MAIN`, `:SOURce`, `:TIMeout:AUTO ON`, `:ENABle ON`), taken in turn. The wrapper adds the `ref` parameter and records the `(kind, src, src2)` tuple in a per-instance dict (before the instrument call) so `read_measurement(ref)` knows which to query. The `ref` is a wrapper-side concept — the SCPI command itself does not see the ref.

### 5.5 `read_measurement`

```python
def read_measurement(self, ref: int | str) -> float: ...
```

Read the current value of the measurement previously enabled under `ref`.

| Parameter | Type | Notes |
|---|---|---|
| `ref` | int \| str | The same `ref` passed to `enable_measurement(ref, ...)` earlier (`3` and `"3"` are the same ref). |

**Returns** the measurement value as a Python `float`. The unit is implicit (V for voltage kinds, s for time kinds, etc.) per its kind's quantity (`SCPI_Oscilloscope_Text_Procedure_v2.md`, "Closed list of `<english_kind>` values" and "Units"). The driver does not return a unit; generated code records the value with the kind's unit. SCPI's "no value" (9.9E37 and above) is returned as `NaN`.

**Raises:**
- `KeyError` if `read_measurement(ref)` is called without a prior `enable_measurement(ref, ...)` on this instance. The run's handler catches it.
- Generic adapter (and Rigol): `NotSupportedError` when the instrument answers none of its query forms with a number — it swallows each form's error (`SCPIError`, `VisaIOError`, a reply with no number) and tries the next.
- Keysight: `NotSupportedError` for any failure of its one query (the error is wrapped).
- R&S: nothing is wrapped — `SCPIError` (an instrument error, or a `:RESult?` reply with no number), `NotSupportedError` (a failed command answered with an unsupported-command error, §7.2) or `pyvisa.errors.VisaIOError` propagate as raised, from the query or from setting up the measurement place again.
- `NotConnectedError` as per §5.1.

**Generated call site**:

```python
 record_measurement(results, 1, float(scope.read_measurement(ref=1)), unit='V', res=res)
```

The `float(...)` wrapper is intentional — the labscpi return is already a float, but the wrapper guarantees the type at the driver-call boundary.

**Underlying labscpi.** The labscpi class exposes `get_measure(kind, src="CHAN1", src2=None) -> float`. The generic adapter tries `:MEAS:ITEM? <token>,<src>[,<src2>]`, then `:MEAS:<token>? <src>[,<src2>]`, then the `,DEF,DEF` form (a Rigol average: `:MEAS:ITEM? VAVG,CHAN1`); Keysight queries `:MEASure:<token>? <src>[,<src2>]`; R&S reads its measurement place's `:RESult?`. The wrapper takes a `ref`, looks up the recorded `(kind, src, src2)` tuple, and delegates. It re-issues the SCPI query each call (no client-side caching); this is intentional so multiple `read_measurement(ref)` calls in different steps see fresh values.

### 5.6 `save_screenshot`

```python
def save_screenshot(self, filename: str, label: Optional[str] = None) -> None: ...
```

Capture a screenshot from the scope and write it to `filename`.

| Parameter | Type | Notes |
|---|---|---|
| `filename` | str | Output filename. Path is relative to the test cwd (typically the test folder). The driver writes the file using the captured PNG bytes; the file is created or overwritten. |
| `label` | str \| None | Optional label for evidence cross-reference. The driver discards it (no metadata write in the PNG); generated code records the evidence itself with `res.add_evidence(label=..., path=..., meas_id=...)`. |

**Returns** `None` on success. **Raises** as per §5.1, plus:
- `OSError` on file write failure (e.g. read-only filesystem, permission denied, disk full). Propagates uncaught — the run's handler catches it and the test ends with the exception recorded.

**Generated call sites** (`scope.screenshot`):

```python
 # Minimal form (no label; the file name defaults to step_<n>_<ID>.png):
 if SCOPE_REMOTE:
 scope.save_screenshot(filename='step_16_SCOPE.png')
 else:
 _rb_prompt("<the step's line, naming the file to save>", res.log)
 res.add_evidence(label='step_16_SCOPE.png', path='step_16_SCOPE.png', meas_id=None)

 # With label (remote branch):
 scope.save_screenshot(filename='vout1_steady.png', label='VOUT1 steady')
```

`filename` and `label` are passed by keyword. The `res.add_evidence(...)` line follows the remote / manual branches (label: the step's label, else the file name).

**Underlying labscpi.** The labscpi class exposes `screenshot_png() -> bytes`. The generic adapter (Rigol inherits it) reads an IEEE block from `:DISPlay:DATA? PNG,SCReen,ON`, then `:DISP:DATA? PNG,SCREEN,ON`, then `:DISP:DATA? PNG`, falling back to `:HCOPy:DEVice:LANGuage PNG` + `:HCOPy:IMMediate` and a raw read; Keysight reads `:DISP:DATA? PNG`; R&S sends `:HCOP:DEV:LANG PNG` + `:HCOP:IMM` and reads the raw reply. The wrapper calls `screenshot_png()`, writes the bytes to `filename`, and discards `label`.

The wrapper does not hide the on-screen menu: a procedure that wants a clean image has a `scope.menu_off` step (`menu_off()`) before the screenshot.

### 5.7 Accepted tokens

The driver's token sets are the enums in `labscpi.oscilloscope.base`. A method taking one accepts the enum member or its text in any case; a model's `TOKEN_MAP` spells it on the wire.

| Enum | Tokens | Used by |
|---|---|---|
| `Measure` (23) | `VPP`, `VMAX`, `VMIN`, `TOP`, `BASE`, `AVG`, `RMS`, `FREQ`, `PERIOD`, `RISE`, `FALL`, `PDUTY`, `NDUTY`, `PWID`, `NWID`, `RR_DELAY`, `RF_DELAY`, `FR_DELAY`, `FF_DELAY`, `RR_PHASE`, `RF_PHASE`, `FR_PHASE`, `FF_PHASE` | `enable_measurement`, `read_measurement`, `measure_stats` |
| `MathOperator` (30) | `ADD`, `SUBTRACT`, `MULTIPLY`, `DIVIDE`, `INTEGRATE`, `DIFFERENTIATE`, `FFT`, `FFT_PHASE`, `SQRT`, `MAGNIFY`, `ABSOLUTE`, `SQUARE`, `LN`, `LOG`, `EXP`, `TEN`, `LOWPASS`, `HIGHPASS`, `BANDPASS`, `AVERAGE`, `LINEAR`, `MAXIMUM`, `MINIMUM`, `PEAK`, `MAXHOLD`, `MINHOLD`, `TREND`, `BTIMING`, `BSTATE`, `SERCHART` | `set_math_function` (the grammar writes the first four) |
| `TriggerSlope` | `POS`, `NEG`, `BOTH` | `set_trigger(slope=...)` |
| `TriggerSweepMode` | `AUTO`, `NORM`, `SINGLE` | `set_trigger_sweep` |
| `ChannelUnit` | `VOLT`, `AMP` (also the letters `V`, `A`) | `set_channel_units` |

A token outside its set raises `NotSupportedError`. Whether the instrument itself accepts a token (e.g. a binary operator such as `ADD` on every model, a unary one such as `SQRT` given two sources) is the instrument's answer at run time. Coupling has no token set: `set_channel_coupling` sends the mode upper-cased.

---

## 6. Manual-mode handling

### 6.1 No driver-side manual mode

Like `PowerSupply` and `ElectronicLoad`, the `Oscilloscope` class has **no driver-side manual mode**. The class always opens the VISA port on `connect()` and always sends SCPI on the op methods. There is no `manual_override` constructor parameter.

Manual operation is entirely handled by generated branching: when `<ID>_REMOTE = False`, `test.py` runs the manual branch (`_rb_prompt(...)`, or the helper `read_measurement(...)` for a reading) instead of the driver call, and the platform never creates the `Oscilloscope` for that id (its `devices` entry is `None`). A device driven one way only (its declaration's `drive_modes`) gets that branch alone, with no `if`.

### 6.2 Generated branches — special cases

Most scope ops follow the standard `if/else` pattern:

```python
 if SCOPE_REMOTE:
 scope.<method>(...)
 else:
 _rb_prompt("<the step's line>", res.log)
```

Two ops have special manual-mode shapes:

**`scope.measure`** (and `scope.measure_stats`): the manual branch uses the helper `read_measurement(...)` (NOT `_rb_prompt(...)`), so the operator can type a numeric value with optional unit:

```python
 else:
 record_measurement(results, <ref>, read_measurement("<the step's line>", res.log, default_unit='V'), unit='V', res=res)
```

**`scope.screenshot`**: the manual prompt names the file the operator saves by hand, unless the step's line does.

### 6.3 Why no driver-side manual mode

Same rationale as `PowerSupply` (per `SCPI_PSU_API_Contract_v2.md` §6.3) and `ElectronicLoad` (per `SCPI_Electronic_Load_API_Contract_v2.md` §6.3): the labscpi classes were designed assuming the driver always talks to hardware; the generated `if/else` branching subsumes manual-mode use cases.

---

## 7. Behavioral contracts

### 7.1 Logging

The class does NOT append per-call log lines to a per-test list. It uses Python's `logging` module: a `logger` parameter at construction (default `logging.getLogger(__name__ + ".scope")`), DEBUG-level SCPI trace. `initialize()` logs one INFO line naming the adapter it picked, as `PowerSupply` does (`oscilloscope: adapter RigolDS1000Z (RIGOL TECHNOLOGIES, DS1054Z)`, or `oscilloscope: generic adapter (maker '…' not known)`).

Same rationale as `PowerSupply` (per `SCPI_PSU_API_Contract_v2.md` §7.1). `selftest_interface()` streams its progress at INFO on the same logger.

### 7.2 Error handling

- `check_errors=True` (default): every write and every query (except a `SYST:ERR?` query) is followed by reading the error queue (`SYST:ERR?`, up to 16 entries); a non-zero entry raises `SCPIError`. A queue that cannot be read is skipped (logged at DEBUG).
- `wait_opc=True` (default): every write is followed by `*OPC?` blocking until completion (then the error queue again). `single()` and an R&S `SINGLE` sweep skip it: they complete only on a trigger.
- A write or query that fails at the transport triggers one quick recovery (`SYST:ERR?` then `*CLS`, 100 ms timeout): an unsupported-command error (`-113`, `-102`, `-420`, "undefined header", …) raises `NotSupportedError`, another error message `SCPIError`, and no message re-raises the original exception.

Both flags are constructor-controlled and the platform never overrides them. The exceptions live in `labscpi.oscilloscope.base`: `ScopeError`, and its subclasses `NotConnectedError`, `SCPIError`, `NotSupportedError`, `RangeError` (a channel below 1).

### 7.3 Connection retry

The constructor's `retries=10, retry_delay=0.1` defaults apply only to `connect()` (not to per-method calls). Any failed attempt is retried on the same address, sleeping `retry_delay` seconds between attempts; on `VI_ERROR_RSRC_NFOUND` the driver also drops its ResourceManager reference so the next attempt fetches one anew.

After `connect()` succeeds, per-method calls have no automatic retry; transient SCPI failures propagate as `SCPIError` or `pyvisa.errors.VisaIOError`. The run's `except BaseException` handler catches them.

### 7.4 Thread safety

The class is **not** thread-safe. A single `Oscilloscope` instance MUST NOT be used from more than one thread concurrently.

### 7.5 Reentrancy

`connect()`, `initialize()`, `close()`, `single()`, `wait_acquisition_complete()`, `force_acquisition_stop()`, `enable_measurement()`, `read_measurement()`, `save_screenshot()` are NOT safe to call recursively from a signal handler.

### 7.6 Per-instance measurement registry

The wrapper layer (per §2.2) maintains a per-instance dict mapping `str(ref) → (kind, source_channel, source_channel_2)`. The dict is populated by `enable_measurement(ref, kind, source_channel, source_channel_2=None)` (a second call for the same ref replaces the entry) and queried by `read_measurement(ref)`. The dict is per-instance: if a procedure has two scope ids, each has its own registry. For single-source kinds `source_channel_2` is `None`; for dual-source kinds it carries the second channel.

The dict is private (`_v2_meas_refs`); callers do not enumerate or mutate it. It is NOT reset by `close()`: a ref enabled before a close still reads after a re-connect, the instrument answering for its own current measurement set-up (a `reset()` clears that on the instrument, and on an R&S the measurement places the adapter kept).

---

## 8. Multi-instance naming

When a procedure declares two or more `scope` equipment ids, the platform creates one `Oscilloscope` instance per id, and `test.py` has module-level constants and a local variable per id.

### 8.1 Worked example

For:

```
## Equipment
SCOPE_PRIMARY : scope channels=[1, 2]
SCOPE_AUX : scope channels=[1]
```

with inventory:

```json
{
 "SCOPE_PRIMARY": {"type": "scope", "visa": "TCPIP0::192.168.1.42::INSTR", "timeout_ms": 5000, "remote": true},
 "SCOPE_AUX": {"type": "scope", "visa": "TCPIP0::192.168.1.43::INSTR", "timeout_ms": 5000, "remote": true}
}
```

`test.py` has the constants (one per declared setting, in the declaration's order, then the drive mode) and the inventory over them:

```python
SCOPE_PRIMARY_VISA = 'TCPIP0::192.168.1.42::INSTR'
SCOPE_PRIMARY_TIMEOUT_MS = 5000
SCOPE_PRIMARY_REMOTE = True
SCOPE_AUX_VISA = 'TCPIP0::192.168.1.43::INSTR'
SCOPE_AUX_TIMEOUT_MS = 5000
SCOPE_AUX_REMOTE = True

INVENTORY = {
 "SCOPE_PRIMARY": {"pack": "labscpi_pack", "type": "scope", "remote": SCOPE_PRIMARY_REMOTE, "visa": SCOPE_PRIMARY_VISA, "timeout_ms": SCOPE_PRIMARY_TIMEOUT_MS},
 "SCOPE_AUX": {"pack": "labscpi_pack", "type": "scope", "remote": SCOPE_AUX_REMOTE, "visa": SCOPE_AUX_VISA, "timeout_ms": SCOPE_AUX_TIMEOUT_MS},
}
```

(Note: no channel constant for scopes; the pack declares no `channels` setting for a scope, the channel list stays in the equipment line.)

And the bring-up, inside `main()`'s `try:`:

```python
open_devices(ctx, res, devices, INVENTORY)
scope_primary = devices.get('SCOPE_PRIMARY')
scope_aux = devices.get('SCOPE_AUX')
```

`open_devices` creates, connects, initializes and resets each remote scope the run owns; one a Bench session already holds is adopted as it is (§3.4). The two instances are independent: separate VISA sessions, separate brand adapters, separate measurement registries.

### 8.2 Local variable name derivation

| Equipment id | Local variable |
|---|---|
| `SCOPE` | `scope` |
| `SCOPE_PRIMARY` | `scope_primary` |
| `SCOPE_AUX` | `scope_aux` |

The derivation is `<id>.lower()` with every non-word character turned into `_` (an id not starting with a letter gets a leading `_`, a Python keyword a trailing one); the constants' prefix is the same name upper-cased.

### 8.3 No switch-off

Unlike `PowerSupply`/`ElectronicLoad`, the scope's declaration has no switch-off (`"safe_off": null`): the cleanup's switch-off sweep does nothing for a scope and asks no SAFE STATE of a manual one; only the close runs `scope.close()` (an owned, remote scope).

Future spec revisions may add a scope-disarm switch-off if it becomes safety-relevant. Not in v2.0.0.

---

## 9. Error semantics summary

| Method | Raises | Notes |
|---|---|---|
| `__init__` | none | Pure constructor; never raises. |
| `connect` | `ScopeError` (after `retries + 1` failed attempts, the last error as `__cause__`) | Any failure is retried. Without pyvisa the module does not import (`ImportError`). |
| `initialize` | `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` | |
| `close` | the resource's own close error | Idempotent; the instance is reset anyway. |
| `single` | `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` | |
| `wait_acquisition_complete` | `RuntimeError` (timeout), `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` | |
| `wait_for_single_acq_complete` | `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` | A timeout returns `False`. |
| `acquire` | as `wait_acquisition_complete` | Forcing: only a timeout after the forced trigger raises. |
| `enable_measurement` | `NotSupportedError` (unknown kind, no form accepted), `NotConnectedError`, `SCPIError` (R&S), `pyvisa.errors.VisaIOError` | |
| `read_measurement` | `KeyError` (missing ref), `NotSupportedError` (no form answered), `NotConnectedError`; on R&S also `SCPIError`, `pyvisa.errors.VisaIOError` | Generic / Rigol / Keysight wrap instrument errors into `NotSupportedError`; R&S does not (§5.5). |
| `save_screenshot` | `OSError` (file write), `NotConnectedError`, `SCPIError`, `NotSupportedError`, `pyvisa.errors.VisaIOError` | |
| `set_trigger`, `set_trigger_sweep`, `set_channel_units`, `set_math_function` | `NotSupportedError` (token outside its set, §5.7), plus as `single` | |
| `set_probe_attenuation` | `ValueError` (Rigol: factor not in its list), plus as `single` | |

Before `initialize()` a connected instance has no adapter: a method that needs one fails (`AttributeError`; `set_channel_enabled` / `is_channel_enabled` check first and raise `AssertionError`). The run's `except BaseException` handler catches every exception type listed above. The forced path of `scope.acquire` tests `wait_for_single_acq_complete`'s `False`; generated code wraps no driver call in a `try/except`.

---

## 10. Bijection notes

### 10.1 The driver is on the code-side only

The methods specified here appear only in the generated `test.py`. Canonical text and JSON never name `Oscilloscope` or its methods.

### 10.2 No code-to-JSON recognition

The direction is one way: the procedure (text ⇄ JSON) generates `test.py`. Nothing reads a `test.py` back into JSON, so no AST pattern of a call is part of this contract. The driver wiring check (§2.1) is what runs the generated calls against the class.

### 10.3 Method-name ABI

Renaming any of the names in §2 is a v3.0.0 event because:

1. The pack's code generation (`scope_codegen.py`) writes the names and their keyword arguments into every generated `test.py`.
2. The pack's device declaration (`rules_index.json`, `devices.scope`) names `Oscilloscope`, `connect`, `initialize`, `reset`, `close`, `set_timeout`, `query_raw` and `write_raw`.
3. Existing `test.py` files are not regenerated by the Bench: they keep calling the old names.

The wrapper-vs-underlying distinction (§2.2) is internal: the wrapper names are the v2.0.0 ABI; the underlying labscpi method names may evolve within the wrapper as long as the wrapper continues to expose §2's contract names with §5's signatures.

### 10.4 What about the wider class API?

Methods like `get_channel_scale`, `get_trigger_sweep`, `get_trigger_status`, `set_math_source`, `set_math_operator`, `screenshot_png`, `force_acquisition_stop`, `is_channel_enabled` and `selftest_interface` exist on the class but are not called by generated code in v2.0.0. They remain available to handwritten test code (the Bench's equipment self-test runs `selftest_interface`).

---

## 12. Cross-references

- `SCPI_Oscilloscope_Text_Procedure_v2.md` (labscpi_pack rules 2.0.1) — the authoring rules for the canonical text whose steps codegen turns into these method calls; its closed list of measurement kinds with their quantities, and its units.
- Sibling: `SCPI_PSU_API_Contract_v2.md` — the parallel API contract for the `psu` type.
- Sibling: `SCPI_Electronic_Load_API_Contract_v2.md` — the parallel API contract for the `eload` type.
- Legacy: `labscpi_SCOPE_CODEGEN_client_usage.md` v1.x — the predecessor doc this one replaces.

---

## 13. Conformance summary

A `labscpi` installation conforms to this contract iff:

1. The class `labscpi.Oscilloscope` (also `labscpi.oscilloscope_scpi.Oscilloscope`) exists and is importable.
2. Its constructor signature matches §3.1 exactly (positional `visa_address`, keyword-only `timeout_ms`, `check_errors`, `wait_opc`, `logger`, `rm`, `retries`, `retry_delay`, `defer_init_io` with the documented defaults).
3. Each method in §2 is exposed at the documented name with the documented signature (implemented directly on the class, the wrappers per §2.2).
4. `connect()` opens the VISA session, retrying a failed attempt up to `retries` times; `initialize()` issues `*IDN?` and binds a brand adapter; `close()` releases the session idempotently.
5. `wait_acquisition_complete(timeout_ms=...)` raises `RuntimeError` on timeout; `wait_for_single_acq_complete(timeout_ms=...)` returns `False` on timeout (the forced path of `scope.acquire` relies on it).
6. `enable_measurement(ref, kind, source_channel, source_channel_2=None)` records the (kind, channel, channel_2) tuple under `str(ref)`; `read_measurement(ref)` retrieves the value for the previously-recorded tuple.
7. `save_screenshot(filename, label=None)` writes the captured PNG to `filename` and ignores `label` (generated code records the evidence with `res.add_evidence(...)`, not the driver).
8. The constructor is pure (no I/O when `defer_init_io=True`).
9. The class does not introduce a driver-side `manual_override` parameter (per §6.1).
10. Method names listed in §2 are not shadowed by future v2.x.y additions.

The validator does not directly check (1)–(10); they are enforced by the library's own tests under `tests/` and the pack's driver wiring check (§2.1). A procedure pinned to `labscpi@2.0.0` whose installed wheel fails any of the above is a packaging bug, not a procedure bug.
