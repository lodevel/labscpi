"""The measure commands each adapter writes: a two-source kind left without its second source (or given an empty
one) gets CHAN2,
and the Rigol statistics toggle writes its one real command."""
from __future__ import annotations

import pytest

from labscpi.oscilloscope.base import BaseAdapter, Measure
from labscpi.oscilloscope.keysight import KeysightScope
from labscpi.oscilloscope.rigol import RigolScope


class _Session:
    def __init__(self):
        self.sent = []

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return "1.5"


def _sent(adapter_cls, call):
    session = _Session()
    call(adapter_cls(session, "IDN"))
    return session.sent


ADAPTERS = [
    (BaseAdapter, ":MEAS:ITEM RRDelay,CHAN1,CHAN2", ":MEAS:ITEM? RRDelay,CHAN1,CHAN2", ":MEAS:ITEM AVER,CHAN1"),
    (RigolScope, ":MEAS:ITEM RRDelay,CHAN1,CHAN2", ":MEAS:ITEM? RRDelay,CHAN1,CHAN2", ":MEAS:ITEM VAVG,CHAN1"),
    (KeysightScope, ":MEASure:DELay CHAN1,CHAN2", ":MEASure:DELay? CHAN1,CHAN2", ":MEASure:VAV CHAN1"),
]


@pytest.mark.parametrize("adapter, enable, query, _single", ADAPTERS)
@pytest.mark.parametrize("kind", ["RR_DELAY", "rr_delay", Measure.RR_DELAY])
def test_a_two_source_kind_left_without_its_second_source_gets_chan2(adapter, enable, query, _single, kind):
    assert _sent(adapter, lambda a: a.enable_measure(kind, "CHAN1")) == [enable]
    assert _sent(adapter, lambda a: a.get_measure(kind, "CHAN1")) == [query]


@pytest.mark.parametrize("adapter, enable, _query, _single", ADAPTERS)
def test_a_given_second_source_is_written_as_given(adapter, enable, _query, _single):
    assert _sent(adapter, lambda a: a.enable_measure("RR_DELAY", "CHAN1", "CHAN3")) == [enable.replace("CHAN2", "CHAN3")]


@pytest.mark.parametrize("adapter, enable, query, _single", ADAPTERS)
def test_an_empty_second_source_falls_back_to_chan2(adapter, enable, query, _single):
    assert _sent(adapter, lambda a: a.enable_measure("RR_DELAY", "CHAN1", "")) == [enable]
    assert _sent(adapter, lambda a: a.get_measure("RR_DELAY", "CHAN1", "")) == [query]


@pytest.mark.parametrize("adapter, _enable, _query, single", ADAPTERS)
def test_a_single_source_kind_stays_single_source(adapter, _enable, _query, single):
    assert _sent(adapter, lambda a: a.enable_measure("AVG", "CHAN1")) == [single]


@pytest.mark.parametrize("on, cmd", [(True, ":MEASure:STATistic:DISPlay ON"), (False, ":MEASure:STATistic:DISPlay OFF")])
def test_rigol_measure_stats_toggle_writes_the_real_command(on, cmd):
    assert _sent(RigolScope, lambda a: a.enable_measure_stats(on)) == [cmd]
