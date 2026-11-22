"""A load's input state read back after it is switched (``INP?``).

A load that answers the other state raises: it kept sinking, or never started. A load that does
not answer the read-back carries on, and so does one that answers something that is no state.
What is sent is pinned, on the library's fake load. The EA identity is in the shape the
instrument really answers (the serial is made up); what the real load answers to ``INP?`` is
not known here: the replies below are made up.
"""
from __future__ import annotations

import pytest

from labscpi import eload_scpi

IDN_EA_EL_9200 = "EA Elektro-Automatik GmbH, EL 9200-36 DT, 0000000002, V2.05 15.10.2021 V3.09 31.08.2020 V1.0.2,"
IDN_GENERIC = "ITECH Ltd., IT8511A+, 000007, 1.24"


class _Load(eload_scpi.MockLoadResource):
    """The library's fake load, recording the commands it gets (not the session's own SYST:ERR?
    and *OPC?). *reads_back* replaces its answer to INP?: a text, or an error to raise."""

    def __init__(self, idn, reads_back=None):
        super().__init__(idn)
        self.sent, self.reads_back = [], reads_back

    def write(self, cmd):
        self.sent.append(cmd)
        super().write(cmd)

    def query(self, cmd):
        if cmd not in ("SYST:ERR?", "*OPC?"):
            self.sent.append(cmd)
        if cmd == "INP?" and self.reads_back is not None:
            if isinstance(self.reads_back, Exception):
                raise self.reads_back
            return self.reads_back
        return super().query(cmd)


def _connected(idn, reads_back=None):
    resource = _Load(idn, reads_back)
    load = eload_scpi.ElectronicLoad("X", rm=eload_scpi.MockResourceManager(resource))
    load.connect()
    load.initialize()
    del resource.sent[:]
    return load, resource


@pytest.mark.parametrize("idn", [IDN_EA_EL_9200, IDN_GENERIC], ids=["ea-el-9200", "generic"])
@pytest.mark.parametrize(
    ("on", "reads_back", "message"),
    [
        pytest.param(False, "ON\n", "Input state mismatch (asked OFF, the load answers ON)", id="stays-on"),
        pytest.param(False, "1\n", "Input state mismatch (asked OFF, the load answers 1)", id="stays-on-digit"),
        pytest.param(True, "OFF\n", "Input state mismatch (asked ON, the load answers OFF)", id="stays-off"),
        pytest.param(True, "0\n", "Input state mismatch (asked ON, the load answers 0)", id="stays-off-digit"),
    ],
)
def test_a_load_that_answers_the_other_state_raises(idn, on, reads_back, message):
    load, _ = _connected(idn, reads_back)
    with pytest.raises(eload_scpi.SCPIError) as failure:
        load.set_output(1, on)
    assert str(failure.value) == message


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize(
    "reads_back",
    [
        pytest.param(TimeoutError("no reply"), id="no-answer"),
        pytest.param("\n", id="empty-answer"),
        pytest.param("REMOTE\n", id="no-state-word"),
    ],
)
def test_a_load_that_does_not_answer_a_state_carries_on(on, reads_back):
    load, resource = _connected(IDN_EA_EL_9200, reads_back)
    load.set_output(1, on)
    assert resource.sent[-1] == "INP?"                  # it was asked


@pytest.mark.parametrize(
    ("idn", "adapter", "on", "off"),
    [
        pytest.param(IDN_EA_EL_9200, eload_scpi.EA_EL9000Adapter, ["INP ON", "INP?"], ["INP OFF", "INP?"], id="ea-el-9200"),
        pytest.param(IDN_GENERIC, eload_scpi.BaseAdapter, ["INST:NSEL 1", "INP ON", "INP?"], ["INST:NSEL 1", "INP OFF", "INP?"], id="generic"),
    ],
)
def test_what_is_sent_to_switch_a_load(idn, adapter, on, off):
    load, resource = _connected(idn)
    assert type(load._adapter) is adapter
    load.set_output(1, True)                            # the fake answers the state it was set to
    assert resource.sent == on
    del resource.sent[:]
    load.set_output(1, False)
    assert resource.sent == off
