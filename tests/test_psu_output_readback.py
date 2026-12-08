"""A supply's output state read back after it is switched.

The check is written once, in the common adapter: an instrument that answers the other state
raises, and the message names it by the brand and model of its own identity; one that does not
answer carries on. An adapter decides whether it reads back: the generic one, Rigol, the two CPX
and the EA 9080 do, the others do not. What each adapter sends is pinned, on the library's fake
supply. The EA identity is in the shape the instrument really answers (the serial is made up).
"""
from __future__ import annotations

import re

import pytest

from labscpi import psu_scpi

IDN_EA_PS_9080 = "EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T, 0000000001, V2.05 15.10.2021 V3.09 31.08.2020 V1.0.2,"
IDN_GENERIC = "KEYSIGHT TECHNOLOGIES,E36312A,MY00000001,2.1.0"
IDN_RIGOL = "RIGOL TECHNOLOGIES,DP832,DP8C000000,00.01.00"
IDN_CPX400 = "THURLBY THANDAR, CPX400DP, 000001, 1.00-1.00"
IDN_CPX200 = "THURLBY THANDAR, CPX200DP, 000002, 1.00-1.00"
IDN_RS = "Rohde&Schwarz,NGE103B,000005,1.54"
IDN_TTI = "THURLBY THANDAR, QL355TP, 000003, 1.00-1.00"
IDN_EA_OTHER = "EA Elektro-Automatik GmbH & Co. KG, PS 2042-20 B, 0000000004, V1.01"

STATE_QUERIES = ("OUTP?", "OUTP:STAT?", "OP1?")


class _Supply(psu_scpi.MockVisaResource):
    """The library's fake supply, recording the commands it gets (not the session's own SYST:ERR?
    and *OPC?). *reads_back* replaces its answer to a state query: a text, or an error to raise."""

    def __init__(self, idn, reads_back=None):
        super().__init__(idn)
        self.sent, self.reads_back = [], reads_back

    def write(self, cmd):
        self.sent.append(cmd)
        if not cmd.startswith("OUTP CH"):       # the library's fake cannot read "OUTP CH1,OFF"
            super().write(cmd)

    def query(self, cmd):
        if cmd not in ("SYST:ERR?", "*OPC?"):
            self.sent.append(cmd)
        if cmd in STATE_QUERIES and self.reads_back is not None:
            if isinstance(self.reads_back, Exception):
                raise self.reads_back
            return self.reads_back
        return super().query(cmd)


def _connected(idn, reads_back=None):
    resource = _Supply(idn, reads_back)
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    del resource.sent[:]
    return psu, resource


@pytest.mark.parametrize(
    ("idn", "adapter", "name"),
    [
        pytest.param(IDN_EA_PS_9080, psu_scpi.EA9080Adapter, "EA Elektro-Automatik GmbH & Co. KG PS 9080-60 T", id="ea-ps-9080"),
        pytest.param(IDN_RIGOL, psu_scpi.RigolAdapter, "RIGOL TECHNOLOGIES DP832", id="rigol"),
        pytest.param(IDN_CPX400, psu_scpi.TTICPX400DPAdapter, "THURLBY THANDAR CPX400DP", id="cpx400dp"),
        pytest.param(IDN_CPX200, psu_scpi.TTICPX200DPAdapter, "THURLBY THANDAR CPX200DP", id="cpx200dp"),
        pytest.param(IDN_GENERIC, psu_scpi.BaseAdapter, "KEYSIGHT TECHNOLOGIES E36312A", id="generic"),
    ],
)
def test_an_output_that_reads_back_the_other_state_raises_naming_the_instrument(idn, adapter, name):
    psu, _ = _connected(idn, reads_back="0\n")
    assert type(psu._adapter) is adapter
    with pytest.raises(psu_scpi.SCPIError) as failure:
        psu.output(1, True)
    assert str(failure.value) == f"{name}: output 1 did not switch ON (state read back)"

    psu, _ = _connected(idn, reads_back="1\n")
    with pytest.raises(psu_scpi.SCPIError) as failure:
        psu.output(1, False)
    assert str(failure.value) == f"{name}: output 1 did not switch OFF (state read back)"


def test_an_instrument_with_no_usable_identity_is_named_by_its_adapters_brand():
    psu, _ = _connected("", reads_back="0\n")
    with pytest.raises(psu_scpi.SCPIError, match=r"^Generic: output 1 did not switch ON \(state read back\)$"):
        psu.output(1, True)


@pytest.mark.parametrize("idn", [IDN_EA_PS_9080, IDN_RIGOL, IDN_CPX400, IDN_CPX200, IDN_GENERIC])
def test_an_output_whose_read_back_is_not_answered_carries_on(idn):
    psu, resource = _connected(idn, reads_back=TimeoutError("no reply"))
    psu.output(1, True)
    assert set(resource.sent) & set(STATE_QUERIES)      # it was asked


@pytest.mark.parametrize(
    ("idn", "adapter", "sent"),
    [
        pytest.param(IDN_RS, psu_scpi.RohdeSchwarzAdapter, ["INST:NSEL 1", "OUTP:STAT ON"], id="rohde-schwarz"),
        pytest.param(IDN_TTI, psu_scpi.AimTTiAdapter, ["OUTP 1,ON"], id="aim-tti"),
        pytest.param(IDN_EA_OTHER, psu_scpi.EAAdapter, ["INST:NSEL 1", "OUTP:STAT ON"], id="ea-other-model"),
    ],
)
def test_an_adapter_that_does_not_read_back_still_does_not(idn, adapter, sent):
    psu, resource = _connected(idn, reads_back="0\n")
    assert type(psu._adapter) is adapter
    psu.output(1, True)                                 # the other state would be answered: it is not asked
    assert resource.sent == sent


# What each adapter sends to switch output 1 ON then OFF (reads_back: what the fake answers to the
# state query when the library's fake has no answer of its own for it).
SENT = {
    IDN_EA_PS_9080: (None, ["OUTP:STAT ON", "OUTP?"], ["OUTP:STAT OFF", "OUTP?"]),
    IDN_RIGOL: (None, ["INST:NSEL 1", "OUTP ON", "INST:NSEL 1", "OUTP?", "INST:NSEL 1", "OUTP?"],
                ["INST:NSEL 1", "OUTP OFF", "INST:NSEL 1", "OUTP?", "INST:NSEL 1", "OUTP?"]),
    IDN_GENERIC: (None, ["INST:NSEL 1", "OUTP ON", "INST:NSEL 1", "OUTP?"], ["INST:NSEL 1", "OUTP OFF", "INST:NSEL 1", "OUTP?"]),
    IDN_CPX400: ("1\n", ["OP1 1", "OP1?"], None),
    IDN_CPX200: ("1\n", ["OP1 1", "OP1?"], None),
}


@pytest.mark.parametrize("idn", list(SENT))
def test_what_an_adapter_that_reads_back_sends_to_switch_an_output(idn):
    reads_back, on, off = SENT[idn]
    psu, resource = _connected(idn, reads_back)
    psu.output(1, True)
    assert resource.sent == on
    if off is not None:
        del resource.sent[:]
        psu.output(1, False)
        assert resource.sent == off


class _StuckOn(_Supply):
    """The fake DP832 whose output *stuck* stays on whatever it is told."""

    def __init__(self, idn, stuck):
        super().__init__(idn)
        self.stuck = stuck

    def write(self, cmd):
        if cmd.startswith("OUTP") and self.state["ch"] == self.stuck:
            self.sent.append(cmd)
            return
        super().write(cmd)


def test_output_all_switches_every_output_and_names_the_one_that_did_not():
    """Owner OK 2026-12-07 (code tests' end): output_all goes through every output of the model,
    a failure on one never stopping the others, then raises naming it (it stopped at the first
    failure, silently, and tried outputs 1 to 4 whatever the model)."""
    resource = _StuckOn(IDN_RIGOL, stuck=2)
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    resource.state["out"].update({1: True, 2: True, 3: True})
    with pytest.raises(psu_scpi.PSUError) as failure:
        psu.output_all(False)
    assert str(failure.value).startswith(
        "Output 2 could not be switched OFF (output 2: RIGOL TECHNOLOGIES DP832: output 2 did not"
    )
    assert resource.state["out"] == {1: False, 2: True, 3: False}


def test_output_all_of_a_single_output_supply_switches_its_one_output():
    """The owner's supply (its real identity): output 1 alone, as output(1, False) switches it."""
    psu, resource = _connected(IDN_EA_PS_9080, reads_back="0\n")
    psu.output_all(False)
    sent = list(resource.sent)
    del resource.sent[:]
    psu.output(1, False)
    assert psu._adapter.channel_count == 1 and sent == resource.sent


IDN_UNLISTED_RIGOL = "RIGOL TECHNOLOGIES,UNLISTED,DP0C000000,00.01.00"
UNLISTED_HINT = (
    "; the number of outputs of this model is not in the driver:"
    " add the model and its number of outputs to the driver (channel_count)"
)


class _Unlisted(_Supply):
    """A two-output supply of a model its adapter does not list: selecting an output it lacks
    puts an error in its queue (a placeholder text: no real instrument's reply was saved), as an
    instrument refusing a command does; output *stuck* stays ON; selecting output *times_out*
    gets no reply, as an instrument that stopped answering."""

    def __init__(self, idn=IDN_UNLISTED_RIGOL, stuck=None, times_out=None):
        super().__init__(idn)
        del self.state["out"][3]
        self.stuck, self.times_out = stuck, times_out

    def write(self, cmd):
        select = re.match(r"INST:(?:NSEL |SEL CH)(\d)$", cmd)
        if select and int(select[1]) == self.times_out:
            self.sent.append(cmd)
            raise TimeoutError("no reply")
        if select and int(select[1]) not in self.state["out"]:
            self.sent.append(cmd)
            self.state["err"].append('-222,"Data out of range"')
        elif cmd.startswith("OUTP") and self.state["ch"] == self.stuck:
            self.sent.append(cmd)
        else:
            super().write(cmd)


def _unlisted(**kwargs):
    resource = _Unlisted(**kwargs)
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    assert psu._adapter.channel_count is None
    resource.state["out"].update({1: True, 2: True})
    return psu, resource


@pytest.mark.parametrize("stuck", [None, 2])
def test_output_all_of_an_unlisted_model_switches_each_output_it_has_and_never_a_missing_one(stuck):
    """Owner 2026-12-07 (no false error): a model no adapter lists has outputs 1 to 4 tried, each
    one past the first selected first; one whose selection the instrument refuses does not exist
    and ends them, nothing said; one that stays ON is raised, named, with the way to add the
    model's count."""
    psu, resource = _unlisted(stuck=stuck)
    assert type(psu._adapter) is psu_scpi.RigolAdapter
    if stuck is None:
        psu.output_all(False)
        assert resource.state["out"] == {1: False, 2: False}
    else:
        with pytest.raises(psu_scpi.PSUError) as failure:
            psu.output_all(False)
        assert str(failure.value).startswith(
            "Output 2 could not be switched OFF (output 2: RIGOL TECHNOLOGIES UNLISTED: output 2"
        )
        assert str(failure.value).endswith(UNLISTED_HINT)
        assert resource.state["out"] == {1: False, 2: True}
    assert "INST:NSEL 4" not in resource.sent  # output 3 refused: the sweep ended there


@pytest.mark.parametrize(
    "idn",
    [pytest.param(IDN_UNLISTED_RIGOL, id="rigol"), pytest.param(IDN_TTI, id="aim-tti")],
)
def test_an_unlisted_models_output_that_does_not_answer_is_said_never_taken_as_missing(idn):
    """Review round 7: only the instrument refusing a selection says an output is missing; a
    selection that gets no reply (a timeout, a lost connection) is a failure, named (the Aim-TTi
    adapter took any failure of its selection for "not supported", the sweep ending silently
    with output 2 maybe still ON)."""
    psu, resource = _unlisted(idn=idn, times_out=2)
    with pytest.raises(psu_scpi.PSUError) as failure:
        psu.output_all(False)
    message = str(failure.value)
    assert message.startswith("Output 2 could not be switched OFF (output 2: no reply)")
    assert message.endswith(UNLISTED_HINT)
    assert resource.state["out"][1] is False
    assert "INST:NSEL 4" not in resource.sent  # output 3 refused: the sweep ended there
