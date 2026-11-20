"""A channel is a number plus its kind (analog, or math with ``math=True``); each model spells
both kinds where it builds the channel token. A source named as the procedure names it
(``CHAN<n>``, ``MATH<n>``) reaches the instrument in the model's spelling. Any number goes
through: only the instrument can say it has no such channel."""
from __future__ import annotations

import pytest

from labscpi import Oscilloscope
from labscpi.oscilloscope.base import BaseAdapter
from labscpi.oscilloscope.keysight import KeysightScope
from labscpi.oscilloscope.rigol import RigolMSO2k4k, RigolScope
from labscpi.oscilloscope.rohde_schwarz import RohdeSchwarzScope


class _Session:
    def __init__(self):
        self.sent = []

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return "0.5"


# Each model's math-channel header (analog is CHAN<n> on every model), from its programming manual.
MATH = {BaseAdapter: "MATH", RigolScope: "MATH", RigolMSO2k4k: "MATH",
        KeysightScope: "FUNCtion", RohdeSchwarzScope: "CALCulate:MATH"}
# A model's math channel n as a measure source, where it differs from its header.
SOURCE = {RohdeSchwarzScope: "MA"}


def _math(cls, n):
    """Math channel *n* on *cls*: a one-math model names math 1 bare (`MATH`), every other number numbered."""
    return MATH[cls] if n == 1 and cls is RigolMSO2k4k else f"{MATH[cls]}{n}"


def _adapter(cls):
    # Built without __init__: its token-map check refuses the Keysight and R&S maps, whose
    # eight edge-locked delay/phase kinds share one token by design (a separate matter).
    a = cls.__new__(cls)
    a.s, a.idn = _Session(), "IDN"
    return a


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_channel_gets_its_models_token_and_an_analog_one_chan(cls):
    a = _adapter(cls)
    a.set_channel_scale(2, 0.5, math=True)
    a.set_channel_offset(2, -1.0, math=True)
    a.set_channel_scale(8, 0.2)
    assert a.s.sent == [f":{_math(cls, 2)}:SCAL 0.5", f":{_math(cls, 2)}:OFFS -1.0", ":CHAN8:SCAL 0.2"]


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_channel_is_shown_or_hidden_by_its_models_token(cls):
    a = _adapter(cls)
    a.set_channel_enabled(1, False, math=True)
    a.set_channel_enabled(3, True, math=True)
    assert a.s.sent == [f":{_math(cls, 1)}:DISP OFF", f":{_math(cls, 3)}:DISP ON"]


@pytest.mark.parametrize("cls", list(MATH))
def test_a_source_reaches_the_instrument_in_the_models_spelling(cls):
    a = _adapter(cls)
    assert a._source("CHAN12") == "CHAN12"
    assert a._source("MATH2") == f"{SOURCE.get(cls, MATH[cls])}2"
    assert a._source("MATH1") == (f"{SOURCE[cls]}1" if cls in SOURCE else _math(cls, 1))
    assert a._source("EXT") == "EXT"


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_definition_names_its_slot_and_its_operands_in_the_models_spelling(cls):
    a = _adapter(cls)
    a.set_math_source(2, 1, "CHAN5")
    a.set_math_source(2, 2, "MATH1")
    operand = f"{SOURCE[cls]}1" if cls in SOURCE else _math(cls, 1)
    assert a.s.sent == [f":{_math(cls, 2)}:SOUR1 CHAN5", f":{_math(cls, 2)}:SOUR2 {operand}"]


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
