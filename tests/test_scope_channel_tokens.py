"""A channel is a number plus its kind (analog, or math with ``math=True``); each model spells
both kinds where it builds the channel token. A source named as the procedure names it
(``CHAN<n>``, ``MATH<n>``) reaches the instrument in the model's spelling. Any number goes
through: only the instrument can say it has no such channel."""
from __future__ import annotations

import pytest

from labscpi import Oscilloscope
from labscpi.oscilloscope.base import _ADAPTERS, BaseAdapter
from labscpi.oscilloscope.keysight import KeysightScope, KeysightSingleMath
from labscpi.oscilloscope.rigol import RigolDS1000Z, RigolMSO2k4k, RigolScope
from labscpi.oscilloscope.rohde_schwarz import RohdeSchwarzScope


class _Session:
    def __init__(self):
        self.sent = []

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return "1"


# Each model's math-channel header, from its programming manual (analog is CHAN<n> everywhere).
MATH = {BaseAdapter: "MATH", RigolScope: "MATH", RigolMSO2k4k: "MATH", RigolDS1000Z: "MATH",
        KeysightScope: "FUNCtion", KeysightSingleMath: "FUNCtion", RohdeSchwarzScope: "CALCulate:MATH"}
# The models with one math channel, which their manual names bare (MATH, not MATH1).
SINGLE = {RigolMSO2k4k, RigolDS1000Z, KeysightSingleMath}
# Where a model names a source otherwise than its header: (analog word, math word).
SOURCE = {RohdeSchwarzScope: ("CH", "MA")}


def _math(cls, n):
    """Math channel *n*'s header on *cls*: math 1 bare on a one-math model, every other number numbered."""
    return MATH[cls] if n == 1 and cls in SINGLE else f"{MATH[cls]}{n}"


def _src(cls, word, n):
    """Source CHAN<n> (*word* "CHAN") or MATH<n> (*word* "MATH") as *cls* sends it."""
    if cls in SOURCE:
        return f"{SOURCE[cls][word == 'MATH']}{n}"
    return _math(cls, n) if word == "MATH" else f"CHAN{n}"


def _adapter(cls):
    return cls(_Session(), "IDN")


def test_every_registered_adapter_is_built_by_its_constructor():
    assert set(_ADAPTERS) >= set(MATH) - {BaseAdapter}
    for cls in [BaseAdapter, *_ADAPTERS]:
        assert isinstance(cls(_Session(), "IDN"), cls)


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_channel_gets_its_models_token_and_an_analog_one_chan(cls):
    a = _adapter(cls)
    a.set_channel_scale(2, 0.5, math=True)
    a.set_channel_offset(1, -1.0, math=True)
    a.set_channel_scale(8, 0.2)
    assert a.s.sent == [f":{_math(cls, 2)}:SCAL 0.5", f":{_math(cls, 1)}:OFFS -1.0", ":CHAN8:SCAL 0.2"]


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_channel_is_shown_or_hidden_by_its_models_token(cls):
    a = _adapter(cls)
    a.set_channel_enabled(1, False, math=True)
    a.set_channel_enabled(3, True, math=True)
    word = "STAT" if cls is RohdeSchwarzScope else "DISP"     # R&S: :STATe (CALCulate:MATH<m>:STATe)
    assert a.s.sent == [f":{_math(cls, 1)}:{word} OFF", f":{_math(cls, 3)}:{word} ON"]


@pytest.mark.parametrize("cls", list(MATH))
def test_a_source_reaches_the_instrument_in_the_models_spelling(cls):
    a = _adapter(cls)
    assert a.source_token("CHAN12") == _src(cls, "CHAN", 12)
    assert a.source_token("MATH2") == _src(cls, "MATH", 2)
    assert a.source_token("MATH1") == _src(cls, "MATH", 1)
    assert a.source_token("EXT") == "EXT"


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_definition_names_its_slot_and_its_operands_in_the_models_spelling(cls):
    a = _adapter(cls)
    a.set_math_source(2, 1, "CHAN5")
    a.set_math_source(2, 2, "MATH1")
    assert a.s.sent == [f":{_math(cls, 2)}:SOUR1 {_src(cls, 'CHAN', 5)}",
                        f":{_math(cls, 2)}:SOUR2 {_src(cls, 'MATH', 1)}"]


def test_a_trigger_on_a_math_channel_uses_the_models_token():
    a = _adapter(KeysightScope)
    a.set_trigger(edge_src="MATH1")
    assert a.s.sent == [":TRIG:MODE EDGE", ":TRIG:EDGE:SOUR FUNCtion1"]


def test_a_measure_source_named_math_reaches_the_adapter_in_its_spelling():
    sc = Oscilloscope("USB0::MOCK::INSTR")
    sc._connected = True
    sc._adapter = _adapter(KeysightScope)
    calls = []
    sc._adapter.enable_measure = lambda kind, src, src2=None: calls.append((kind, src, src2))
    sc._adapter.measure_stats = lambda kind, src: calls.append((kind, src)) or {}
    sc.enable_measurement(ref=1, kind="RR_DELAY", source_channel="MATH2", source_channel_2="CHAN6")
    sc.measure_stats("VPP", "MATH3")
    assert calls == [("RR_DELAY", "FUNCtion2", "CHAN6"), ("VPP", "FUNCtion3")]
