"""A channel is a number plus its kind (analog, or math with ``math=True``); each model spells
both kinds where it builds the channel token. A source named as the procedure names it
(``CHAN<n>``, ``MATH<n>``) reaches the instrument in the model's spelling. Any number goes
through: only the instrument can say it has no such channel."""
from __future__ import annotations

import inspect
import math
from contextlib import nullcontext

import pytest

from labscpi import Oscilloscope
from labscpi.oscilloscope.base import _ADAPTERS, BaseAdapter, ChannelUnit, NotSupportedError
from labscpi.oscilloscope.keysight import KeysightScope, KeysightSingleMath
from labscpi.oscilloscope.mocks import MockResourceManager, MockScopeResource
from labscpi.oscilloscope.rigol import RigolDS1000Z, RigolMSO2k4k, RigolScope
from labscpi.oscilloscope.rohde_schwarz import RohdeSchwarzScope


class _Session:
    """Records what is sent; a query answers from *answers* (by command), else "1"."""

    def __init__(self, answers=None):
        self.sent, self.answers = [], answers or {}
        self.resource = None    # no instrument behind it: a reset has nothing to clear, no timeout to stretch

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return self.answers.get(cmd, "1")

    def suspend_opc(self):
        self.sent.append("<no *OPC? wait>")
        return nullcontext()


class _CalculateScope(_Session):
    """A Rigol 2000/4000 whose :CALCulate:MODE? answers the mode last written."""

    def __init__(self, mode):
        super().__init__()
        self.mode = mode

    def write(self, cmd):
        super().write(cmd)
        if cmd.startswith(":CALCulate:MODE "):
            self.mode = cmd.split()[-1]

    def query(self, cmd):
        self.sent.append(cmd)
        return self.mode if cmd == ":CALCulate:MODE?" else "1"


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
    sent = "1.0" if issubclass(cls, RigolScope) else "-1.0"   # a Rigol's own offset shifts the signal
    assert a.s.sent == [f":{_math(cls, 1)}:OFFS {sent}"]


@pytest.mark.parametrize("cls", PLAIN)
def test_a_math_channel_is_shown_or_hidden_by_its_models_token(cls):
    a = _adapter(cls)
    a.set_channel_enabled(1, False, math=True)
    a.set_channel_enabled(3, True, math=True)
    word = "STATe" if cls is RohdeSchwarzScope else "DISP"    # R&S: :STATe (CALCulate:MATH<m>:STATe)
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
    oper = "OPERation" if cls is KeysightScope else "OPER"     # a one-math model's math 2: the common form
    assert a.s.sent == [f":{_math(cls, 2)}:{oper} {sub}",
                        f":{_math(cls, 2)}:SOUR1 {_src(cls, 'CHAN', 5)}",
                        f":{_math(cls, 2)}:SOUR2 {_src(cls, 'MATH', 1)}"]


# --- Rigol DS/MSO2000(A), DS/MSO4000: math 1 is the :CALCulate subsystem (DS2000 PG p.2-70 on) ---

def _writes(a):
    return [c for c in a.s.sent if not c.endswith("?")]


def test_rigol_2k4k_defines_its_math_with_calculate_mode_and_the_operations_sources():
    a = RigolMSO2k4k(_CalculateScope("OFF"), "IDN")
    a.set_math_function(1, "SUBTRACT", "CHAN1", "CHAN2")
    assert _writes(a) == [":CALCulate:MODE SUB", ":CALCulate:SUB:SA CHAN1", ":CALCulate:SUB:SB CHAN2"]


@pytest.mark.parametrize("op, mode", [("ADD", "ADD"), ("MULTIPLY", "MULTiply"), ("DIVIDE", "DIVision")])
def test_rigol_2k4k_names_each_operation_as_calculate_mode_does(op, mode):
    a = _adapter(RigolMSO2k4k)
    a.set_math_operator(1, op)
    assert _writes(a) == [f":CALCulate:MODE {mode}"]


def test_rigol_2k4k_scales_and_offsets_its_math_under_the_scopes_operation_read_once():
    a = _adapter(RigolMSO2k4k, **{":CALCulate_MODE?": "MULT", ":CALCulate_MULT_VSCale?": "2.0"})
    a.set_channel_scale(1, 0.5, math=True)
    a.set_channel_offset(1, -1.0, math=True)
    assert a.get_channel_scale(1, math=True) == 2.0
    assert a.s.sent == [":CALCulate:MODE?", ":CALCulate:MULT:VSCale 0.5", ":CALCulate:MULT:VOFFset 1.0",
                        ":CALCulate:MULT:VSCale?"]


def test_rigol_2k4k_names_its_math_by_the_operation_it_set_without_asking():
    a = _adapter(RigolMSO2k4k)
    a.set_math_function(1, "SUBTRACT", "CHAN1", "CHAN2")
    a.set_channel_scale(1, 0.5, math=True)
    assert a.s.sent == [":CALCulate:MODE SUB", ":CALCulate:SUB:SA CHAN1", ":CALCulate:SUB:SB CHAN2",
                        ":CALCulate:SUB:VSCale 0.5"]


def test_rigol_2k4k_hides_its_math_with_off_and_keeps_its_operation_for_its_settings_and_its_show():
    a = RigolMSO2k4k(_CalculateScope("ADD"), "IDN")      # an operation defined on the scope itself
    a.set_channel_enabled(1, False, math=True)
    assert a.is_channel_enabled(1, math=True) is False
    a.set_channel_scale(1, 0.5, math=True)
    a.set_channel_enabled(1, True, math=True)
    assert a.is_channel_enabled(1, math=True) is True
    assert _writes(a) == [":CALCulate:MODE OFF", ":CALCulate:ADD:VSCale 0.5", ":CALCulate:MODE ADD"]


def test_rigol_2k4k_settings_of_a_math_it_defined_then_hid_go_under_its_operation():
    a = RigolMSO2k4k(_CalculateScope("OFF"), "IDN")
    a.set_math_function(1, "SUBTRACT", "CHAN1", "CHAN2")
    a.set_channel_enabled(1, False, math=True)
    a.set_channel_scale(1, 1.0, math=True)
    assert _writes(a)[-2:] == [":CALCulate:MODE OFF", ":CALCulate:SUB:VSCale 1.0"]


def test_rigol_names_a_division_div():
    a = _adapter(RigolScope)
    a.set_math_operator(1, "DIVIDE")
    assert a.s.sent == [":MATH1:OPER DIV"]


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
    assert a.s.sent == [f':CALCulate:MATH2:EXPRession:DEFine "{word}(CH1,MA1)"']


def test_rs_math_offset_is_its_position_in_divisions_of_its_scale_the_analog_offsets_way():
    # position = -volts / scale, as the R&S analog offset (subtracted) moves its trace
    a = _adapter(RohdeSchwarzScope, **{":CALCulate_MATH2_SCAL?": "0.5", ":CALCulate_MATH2_POSition?": "2"})
    a.set_channel_offset(2, -1.0, math=True)
    assert a.get_channel_offset(2, math=True) == -1.0
    assert a.s.sent == [":CALCulate:MATH2:SCAL?", ":CALCulate:MATH2:POSition 2.0",
                        ":CALCulate:MATH2:POSition?", ":CALCulate:MATH2:SCAL?"]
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
                        ":TRIGger:A:MODE NORM", "<no *OPC? wait>", ":SINGle"]


def test_rs_gives_each_measurement_its_own_place_set_up_once():
    a = _adapter(RohdeSchwarzScope, **{":MEASurement1_RESult?": "2.5"})
    assert a.get_measure("AVG", "MATH1") == 2.5
    a.enable_measure("RF_DELAY", "CHAN1", "CHAN2")
    a.get_measure("AVG", "MATH1")
    assert a.s.sent == [":MEASurement1:MAIN MEAN", ":MEASurement1:SOURce MA1",
                        ":MEASurement1:TIMeout:AUTO ON", ":MEASurement1:ENABle ON", ":MEASurement1:RESult?",
                        ":MEASurement2:MAIN DEL", ":MEASurement2:SOURce CH1,CH2",
                        ":MEASurement2:DELay:SLOPe POSitive,NEGative",
                        ":MEASurement2:TIMeout:AUTO ON", ":MEASurement2:ENABle ON",
                        ":MEASurement1:RESult?"]


def test_rs_reads_measurement_statistics():
    a = _adapter(RohdeSchwarzScope, **{":MEASurement1_RESult_AVG?": "1", ":MEASurement1_RESult_NPEak?": "0.5",
                                        ":MEASurement1_RESult_PPEak?": "1.5", ":MEASurement1_RESult_STDDev?": "0.1"})
    a.enable_measure_stats(True)
    assert a.measure_stats("VPP", "CHAN3") == {"MEAN": 1.0, "MIN": 0.5, "MAX": 1.5, "STD": 0.1}
    a.enable_measure("FREQ", "CHAN1")          # another measurement: its own place, place 1 kept
    assert a.measure_stats("VPP", "CHAN3")["MAX"] == 1.5
    a.clear_measure_stats()
    assert a.s.sent[0] == ":MEASurement1:STATistics ON"
    assert a.s.sent[1:3] == [":MEASurement1:MAIN PEAK", ":MEASurement1:SOURce CH3"]
    assert [c for c in a.s.sent if c.startswith(":MEASurement1:MAIN")] == [":MEASurement1:MAIN PEAK"]
    assert a.s.sent[-2:] == [":MEASurement1:STATistics:RESet", ":MEASurement2:STATistics:RESet"]


def test_rs_reads_a_finished_acquisition_and_forces_a_trigger_by_its_manual():
    a = _adapter(RohdeSchwarzScope, **{":ACQuire_STATe?": "COMP"})
    assert a.get_trigger_status() is True
    a.force_trigger()
    assert a.s.sent == [":ACQuire:STATe?", "*TRG"]


def test_rs_keeps_a_place_per_delay_edge_pair_and_forgets_its_places_on_a_reset():
    a = _adapter(RohdeSchwarzScope)
    a.enable_measure("RR_DELAY", "CHAN1", "CHAN2")
    a.enable_measure("RF_DELAY", "CHAN1", "CHAN2")          # same sources, other edges: its own place
    assert [c for c in a.s.sent if "SLOPe" in c] == [":MEASurement1:DELay:SLOPe POSitive,POSitive",
                                                     ":MEASurement2:DELay:SLOPe POSitive,NEGative"]
    a.reset()                                               # *RST turns every place off
    a.s.sent.clear()
    a.get_measure("RR_DELAY", "CHAN1", "CHAN2")
    assert ":MEASurement3:MAIN DEL" in a.s.sent and a.s.sent[-1] == ":MEASurement3:RESult?"


def test_rs_does_not_keep_a_place_whose_set_up_failed():
    class _Failing(_Session):
        fail = True

        def write(self, cmd):
            if self.fail and ":SOURce" in cmd:
                self.fail = False
                raise OSError("write failed")
            super().write(cmd)
    a = RohdeSchwarzScope(_Failing(), "IDN")
    with pytest.raises(OSError):
        a.get_measure("AVG", "CHAN2")
    a.get_measure("AVG", "CHAN2")
    assert [c for c in a.s.sent if ":SOURce" in c] == [":MEASurement2:SOURce CH2"]


def test_rs_forgets_a_reused_places_old_measurement_before_setting_it_up():
    class _FailingNinth(_Session):
        def write(self, cmd):
            if cmd == ":MEASurement1:SOURce CH9":
                raise OSError("write failed")
            super().write(cmd)
    a = RohdeSchwarzScope(_FailingNinth(), "IDN")
    a.enable_measure("VPP", "CHAN1")                          # place 1
    for n in range(2, 9):
        a.enable_measure("AVG", f"CHAN{n}")                   # places 2..8
    with pytest.raises(OSError):
        a.enable_measure("AVG", "CHAN9")                      # place 1 again: its set-up fails
    a.s.sent.clear()
    a.get_measure("VPP", "CHAN1")                             # VPP no longer claims place 1
    assert ":MEASurement2:MAIN PEAK" in a.s.sent and a.s.sent[-1] == ":MEASurement2:RESult?"


def test_rs_enabling_a_measurement_sets_its_place_up_again_and_a_read_reuses_it():
    a = _adapter(RohdeSchwarzScope)
    a.enable_measure("FREQ", "CHAN1")
    a.enable_measure("FREQ", "CHAN1")                         # the front panel may have changed it
    a.get_measure("FREQ", "CHAN1")
    assert [c for c in a.s.sent if c.endswith("MAIN FREQuency")] == [":MEASurement1:MAIN FREQuency"] * 2
    assert a.s.sent[-1] == ":MEASurement1:RESult?"


def test_a_scpi_no_value_reading_is_nan():
    a = _adapter(BaseAdapter)
    assert math.isnan(a._parse_float("9.91E37")) and math.isnan(a._parse_float("-9.9e37"))
    assert a._parse_float("1.5E3") == 1500.0


@pytest.mark.parametrize("cls, answer, done", [
    (RigolScope, "STOP", True), (RigolScope, "WAIT", False),
    (KeysightScope, "+1", True), (KeysightScope, "+0", False), (BaseAdapter, "1", True),
])
def test_a_finished_acquisition_reads_as_the_model_answers_it(cls, answer, done):
    a = cls(_Session({cls.TRIG_STATUS_QUERY: answer}), "IDN")
    assert a.get_trigger_status() is done


def test_a_reset_forgets_the_rigol_2k4k_math_operation():
    a = RigolMSO2k4k(_CalculateScope("OFF"), "IDN")
    a.set_math_operator(1, "SUBTRACT")
    a.reset()
    a.s.mode = "OFF"
    a.set_channel_enabled(1, True, math=True)
    assert a.s.sent[-1] == ":CALCulate:MODE OFF"            # nothing defined since the reset


def test_the_driver_methods_keep_their_signatures():
    params = inspect.signature(Oscilloscope.set_math_function).parameters
    assert list(params) == ["self", "math", "op", "src_a", "src_b"]
    with pytest.raises(TypeError):
        inspect.signature(Oscilloscope.set_channel_scale).bind(None, ch=1, completely_wrong=True)


@pytest.mark.parametrize("cls, sent", [(RigolScope, "-1.0"), (RigolDS1000Z, "-1.0"), (KeysightScope, "1.0"),
                                       (BaseAdapter, "1.0")])
def test_an_offset_is_the_voltage_at_the_centre_of_the_screen_on_every_scope(cls, sent):
    a = cls(_Session({":CHAN1:OFFS?": sent}), "IDN")
    a.set_channel_offset(1, 1.0)
    assert a.s.sent == [f":CHAN1:OFFS {sent}"]
    assert a.get_channel_offset(1) == 1.0
    a.set_channel_offset(1, 0.0)
    assert a.s.sent[-1] == ":CHAN1:OFFS 0.0"                # a zero is never sent as -0.0


@pytest.mark.parametrize("cls", list(MATH))
@pytest.mark.parametrize("unit, word", [
    ("V", "VOLT"), ("A", "AMP"), ("v", "VOLT"), ("a", "AMP"),                   # the letter, as a procedure writes it
    ("VOLT", "VOLT"), ("amp", "AMP"), (ChannelUnit.VOLT, "VOLT"), (ChannelUnit.AMP, "AMP"),
])
def test_a_channels_unit_is_set_by_its_letter_or_by_its_name(cls, unit, word):
    a = _adapter(cls)
    a.set_channel_units(2, unit)
    assert a.s.sent == [f":CHAN2:UNITs {word}"]


@pytest.mark.parametrize("cls", list(MATH))
def test_a_channels_unit_reads_back_as_before_and_an_unknown_one_is_refused_unsent(cls):
    a = cls(_Session({":CHAN1:UNITs?": "AMP\n"}), "IDN")
    assert a.REV_TOKEN_MAP["channel_unit"] == {"VOLT": "VOLT", "AMP": "AMP"}    # the letters are no reply words
    assert a.get_channel_units(1) == "AMP"
    assert cls(_Session({":CHAN1:UNITs?": "A\n"}), "IDN").get_channel_units(1) == "A"   # an unknown reply, as it came
    a.s.sent.clear()
    for unknown in ("W", "WATT", ""):
        with pytest.raises(NotSupportedError, match="unknown channel_unit token"):
            a.set_channel_units(1, unknown)
    assert a.s.sent == []


def test_the_units_letter_reaches_an_mso5204_as_generated_code_calls_it():
    class _Recording(MockScopeResource):
        def write(self, cmd):
            self.sent = [*getattr(self, "sent", []), cmd]
            super().write(cmd)
    resource = _Recording("RIGOL TECHNOLOGIES,MSO5204,MS5A000000001,00.01.03.02.02")
    sc = Oscilloscope("USB0::MOCK::INSTR", rm=MockResourceManager(resource))
    sc.connect()
    sc.initialize()
    assert type(sc._adapter) is RigolScope
    sc.set_channel_units(1, unit="A")
    sc.set_channel_units(2, unit="V")
    assert resource.sent == [":CHAN1:UNITs AMP", ":CHAN2:UNITs VOLT"]
