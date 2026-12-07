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


class _Unlisted(psu_scpi.MockVisaResource):
    """A two-output supply of a model no adapter lists (an Aim-TTi one: its brand's adapter): a
    command for an output it lacks is refused, its selection too; output *failing* refuses to
    switch; *on* is each output's state."""

    def __init__(self, failing=None):
        super().__init__("THURLBY THANDAR, UNLISTED, 000009, 1.00-1.00")
        self.on, self.failing = {1: True, 2: True}, failing

    def write(self, cmd):
        if select := re.match(r"INST:NSEL (\d)$", cmd):
            if int(select[1]) not in self.on:
                raise OSError(f"refused: {cmd}")
            self.state["ch"] = int(select[1])
        elif output := re.match(r"OUTP (?:CH)?(\d)?,?(ON|OFF)$", cmd):
            number = int(output[1] or self.state["ch"])
            if number not in self.on or number == self.failing:
                raise OSError(f"refused: {cmd}")
            self.on[number] = output[2] == "ON"
        else:
            super().write(cmd)


@pytest.mark.parametrize("failing", [None, 2])
def test_output_all_of_an_unlisted_model_switches_each_output_it_has(failing):
    """Coordinator 2026-12-07: a model no adapter lists has outputs 1 to 4 tried, the first one
    its adapter refuses as absent ending them quietly; an output that is there and fails is
    raised, named."""
    resource = _Unlisted(failing)
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    assert type(psu._adapter) is psu_scpi.AimTTiAdapter and psu._adapter.channel_count is None
    if failing is None:
        psu.output_all(False)
        assert resource.on == {1: False, 2: False}
    else:
        with pytest.raises(psu_scpi.PSUError, match=r"^Output 2 could not be switched OFF \(output 2: refused"):
            psu.output_all(False)
        assert resource.on == {1: False, 2: True}
