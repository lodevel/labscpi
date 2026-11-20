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
    """Records what is sent; a query answers from *answers* (by command), else "1"."""

    def __init__(self, answers=None):
        self.sent, self.answers = [], answers or {}

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return self.answers.get(cmd, "1")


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


def _adapter(cls, **answers):
    return cls(_Session({k.replace("_", ":"): v for k, v in answers.items()}), "IDN")


# Models whose math 1 has its own dialect (tested apart below): the Rigol 2000/4000 :CALCulate.
PLAIN = [cls for cls in MATH if cls is not RigolMSO2k4k]


def test_every_registered_adapter_is_built_by_its_constructor():
    assert set(_ADAPTERS) == set(MATH) - {BaseAdapter}       # a new adapter needs its tokens pinned here
    for cls in [BaseAdapter, *_ADAPTERS]:
        assert isinstance(cls(_Session(), "IDN"), cls)


@pytest.mark.parametrize("cls", list(MATH))
def test_a_math_channel_gets_its_models_token_and_an_analog_one_chan(cls):
    a = _adapter(cls)
    a.set_channel_scale(2, 0.5, math=True)
    a.set_channel_scale(8, 0.2)
    assert a.s.sent == [f":{_math(cls, 2)}:SCAL 0.5", ":CHAN8:SCAL 0.2"]


@pytest.mark.parametrize("cls", [c for c in PLAIN if c is not RohdeSchwarzScope])
def test_a_math_channels_offset_gets_its_models_token(cls):
    a = _adapter(cls)
    a.set_channel_offset(1, -1.0, math=True)
    assert a.s.sent == [f":{_math(cls, 1)}:OFFS -1.0"]


@pytest.mark.parametrize("cls", PLAIN)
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


@pytest.mark.parametrize("cls", [c for c in PLAIN if c is not RohdeSchwarzScope])
def test_a_math_definition_is_its_operation_then_its_sources_in_the_models_spelling(cls):
    a = _adapter(cls)
    a.set_math_function(2, "SUBTRACT", "CHAN5", "MATH1")
    sub = "SUBTract" if cls is BaseAdapter else "SUBT"
    assert a.s.sent == [f":{_math(cls, 2)}:{'OPERation' if MATH[cls] == 'FUNCtion' else 'OPER'} {sub}",
                        f":{_math(cls, 2)}:SOUR1 {_src(cls, 'CHAN', 5)}",
                        f":{_math(cls, 2)}:SOUR2 {_src(cls, 'MATH', 1)}"]


# --- Rigol DS/MSO2000(A), DS/MSO4000: math 1 is the :CALCulate subsystem (DS2000 PG p.2-70 on) ---

def test_rigol_2k4k_defines_its_math_with_calculate_mode_and_the_operations_sources():
    a = _adapter(RigolMSO2k4k, **{":CALCulate_MODE?": "SUB"})
    a.set_math_function(1, "SUBTRACT", "CHAN1", "CHAN2")
    assert a.s.sent == [":CALCulate:MODE SUB",
                        ":CALCulate:MODE?", ":CALCulate:SUB:SA CHAN1",
                        ":CALCulate:MODE?", ":CALCulate:SUB:SB CHAN2"]


@pytest.mark.parametrize("op, mode", [("ADD", "ADD"), ("MULTIPLY", "MULTiply"), ("DIVIDE", "DIVision")])
def test_rigol_2k4k_names_each_operation_as_calculate_mode_does(op, mode):
    a = _adapter(RigolMSO2k4k)
    a.set_math_operator(1, op)
    assert a.s.sent == [f":CALCulate:MODE {mode}"]


def test_rigol_2k4k_scales_and_offsets_its_math_under_the_current_operation():
    a = _adapter(RigolMSO2k4k, **{":CALCulate_MODE?": "MULT", ":CALCulate_MULT_VSCale?": "2.0"})
    a.set_channel_scale(1, 0.5, math=True)
    a.set_channel_offset(1, -1.0, math=True)
    assert a.get_channel_scale(1, math=True) == 2.0
    assert [c for c in a.s.sent if not c.endswith("MODE?")] == [
        ":CALCulate:MULT:VSCale 0.5", ":CALCulate:MULT:VOFFset -1.0", ":CALCulate:MULT:VSCale?"]


def test_rigol_2k4k_shows_its_math_with_its_operation_and_hides_it_with_off():
    a = _adapter(RigolMSO2k4k, **{":CALCulate_MODE?": "OFF"})
    a.set_math_operator(1, "DIVIDE")
    a.set_channel_enabled(1, False, math=True)
    a.set_channel_enabled(1, True, math=True)
    assert a.s.sent == [":CALCulate:MODE DIVision", ":CALCulate:MODE OFF", ":CALCulate:MODE DIVision"]
    assert a.is_channel_enabled(1, math=True) is False


def test_rigol_2k4k_math_2_and_analog_channels_keep_the_common_form():
    a = _adapter(RigolMSO2k4k)
    a.set_channel_scale(2, 0.5, math=True)
    a.set_channel_scale(1, 0.5)
    a.set_math_operator(2, "ADD")
    assert a.s.sent == [":MATH2:SCAL 0.5", ":CHAN1:SCAL 0.5", ":MATH2:OPER ADD"]


# --- R&S RTB/RTM/RTA: an expression, and a position in divisions (RTB 2 UM §16.6.2) ---

@pytest.mark.parametrize("op, word", [("ADD", "ADD"), ("SUBTRACT", "SUB"), ("MULTIPLY", "MUL"), ("DIVIDE", "DIV")])
def test_rs_defines_a_math_channel_by_its_expression(op, word):
    a = _adapter(RohdeSchwarzScope)
    a.set_math_function(2, op, "CHAN1", "MATH1")
    assert a.s.sent == [f':CALCulate:MATH2:EXPR:DEF "{word}(CH1,MA1)"']


def test_rs_math_offset_is_its_position_in_divisions_of_its_scale():
    a = _adapter(RohdeSchwarzScope, **{":CALCulate_MATH2_SCAL?": "0.5", ":CALCulate_MATH2_POS?": "-2"})
    a.set_channel_offset(2, -1.0, math=True)
    assert a.get_channel_offset(2, math=True) == -1.0
    assert a.s.sent == [":CALCulate:MATH2:SCAL?", ":CALCulate:MATH2:POS -2.0",
                        ":CALCulate:MATH2:POS?", ":CALCulate:MATH2:SCAL?"]
    analog = _adapter(RohdeSchwarzScope)
    analog.set_channel_offset(1, 0.3)
    assert analog.s.sent == [":CHAN1:OFFS 0.3"]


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


# --- R&S trigger and measurements (RTB 2 UM §16.5, §16.7.2) ---

def test_rs_triggers_on_the_a_trigger_with_its_level_per_source():
    a = _adapter(RohdeSchwarzScope)
    a.set_trigger(edge_src="CHAN2", level=1.5, slope="BOTH")
    a.set_trigger(edge_src="EXT", level=0.5)
    a.set_trigger_sweep("NORM")
    a.set_trigger_sweep("SINGLE")
    assert a.s.sent == [":TRIGger:A:TYPE EDGE", ":TRIGger:A:SOURce CH2", ":TRIGger:A:LEVel2 1.5",
                        ":TRIGger:A:EDGE:SLOPe EITHer",
                        ":TRIGger:A:TYPE EDGE", ":TRIGger:A:SOURce EXT", ":TRIGger:A:LEVel5 0.5",
                        ":TRIGger:A:MODE NORM", ":SINGle"]


def test_rs_measures_on_measurement_place_1():
    a = _adapter(RohdeSchwarzScope, **{":MEASurement1_RESult?": "2.5"})
    assert a.get_measure("AVG", "MATH1") == 2.5
    a.enable_measure("RF_DELAY", "CHAN1", "CHAN2")
    assert a.s.sent == [":MEASurement1:MAIN MEAN", ":MEASurement1:SOURce MA1", ":MEASurement1:ENABle ON",
                        ":MEASurement1:RESult?",
                        ":MEASurement1:MAIN DEL", ":MEASurement1:SOURce CH1,CH2",
                        ":MEASurement1:DELay:SLOPe POSitive,NEGative", ":MEASurement1:ENABle ON"]


def test_rs_reads_measurement_statistics():
    a = _adapter(RohdeSchwarzScope, **{":MEASurement1_RESult_AVG?": "1", ":MEASurement1_RESult_NPEak?": "0.5",
                                        ":MEASurement1_RESult_PPEak?": "1.5", ":MEASurement1_RESult_STDDev?": "0.1"})
    a.enable_measure_stats(True)
    assert a.measure_stats("VPP", "CHAN3") == {"MEAN": 1.0, "MIN": 0.5, "MAX": 1.5, "STD": 0.1}
    a.clear_measure_stats()
    assert a.s.sent[0] == ":MEASurement1:STATistics ON"
    assert a.s.sent[1:3] == [":MEASurement1:MAIN PEAK", ":MEASurement1:SOURce CH3"]
    assert a.s.sent[-1] == ":MEASurement1:STATistics:RESet"
