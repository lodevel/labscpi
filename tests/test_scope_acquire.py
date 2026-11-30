"""Oscilloscope.acquire makes the calls labscpi's generated `scope.acquire` makes (labscpi 2.0.12).

Not forcing: wait_acquisition_complete. Forcing: only the timeout of wait_for_single_acq_complete forces a
trigger, then wait_acquisition_complete. True when forced. No hardware: a fake session answers the trigger
status; timeout_ms=0 makes each wait read the status exactly once.
"""
from __future__ import annotations

import pytest

from labscpi import Oscilloscope
from labscpi.oscilloscope.base import BaseAdapter
from labscpi.oscilloscope.rigol import RigolScope
from labscpi.oscilloscope.rohde_schwarz import RohdeSchwarzScope

# adapter, status query, an answer "not triggered", an answer "triggered", force command
ADAPTERS = [
    (BaseAdapter, ":TER?", "0", "1", ":TRIGger:FORCe"),
    (RigolScope, ":TRIG:STAT?", "WAIT", "STOP", ":TFORCe"),
    (RohdeSchwarzScope, ":ACQuire:STATe?", "RUN", "COMPlete", "*TRG"),
]


class _Session:
    def __init__(self, answers):
        self.answers = list(answers)
        self.sent = []

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        return self.answers.pop(0)


def _scope(adapter_cls, answers):
    sc = Oscilloscope("USB0::MOCK::INSTR")
    sc._connected = True
    session = _Session(answers)
    sc._adapter = adapter_cls(session, "IDN")
    return sc, session


@pytest.mark.parametrize("adapter, query, idle, done, force", ADAPTERS)
@pytest.mark.parametrize("force_on_timeout", [False, True])
def test_a_trigger_in_time_is_not_forced(adapter, query, idle, done, force, force_on_timeout):
    sc, session = _scope(adapter, [done])
    assert sc.acquire(timeout_ms=0, force_on_timeout=force_on_timeout) is False
    assert session.sent == [query]


@pytest.mark.parametrize("adapter, query, idle, done, force", ADAPTERS)
def test_a_timeout_without_forcing_raises_the_wait_error(adapter, query, idle, done, force):
    sc, session = _scope(adapter, [idle])
    with pytest.raises(RuntimeError, match=r"^wait_acquisition_complete: timed out after 0 ms$"):
        sc.acquire(timeout_ms=0)
    assert session.sent == [query]


@pytest.mark.parametrize("adapter, query, idle, done, force", ADAPTERS)
def test_a_timeout_with_forcing_forces_the_trigger_then_waits(adapter, query, idle, done, force):
    sc, session = _scope(adapter, [idle, done])
    assert sc.acquire(timeout_ms=0, force_on_timeout=True) is True
    assert session.sent == [query, force, query]


@pytest.mark.parametrize("adapter, query, idle, done, force", ADAPTERS)
def test_no_trigger_after_the_forced_one_raises_the_wait_error(adapter, query, idle, done, force):
    sc, session = _scope(adapter, [idle, idle])
    with pytest.raises(RuntimeError, match=r"^wait_acquisition_complete: timed out after 0 ms$"):
        sc.acquire(timeout_ms=0, force_on_timeout=True)
    assert session.sent == [query, force, query]


def _spied(first_wait):
    sc = Oscilloscope("USB0::MOCK::INSTR")
    sc._connected = True
    calls = []
    sc.wait_for_single_acq_complete = lambda timeout_ms: calls.append(("wait_for_single_acq_complete", timeout_ms)) or first_wait
    sc.wait_acquisition_complete = lambda timeout_ms: calls.append(("wait_acquisition_complete", timeout_ms))
    sc.force_trigger = lambda: calls.append(("force_trigger",))
    return sc, calls


@pytest.mark.parametrize("force_on_timeout, first_wait, expected, forced", [
    (False, False, [("wait_acquisition_complete", 2500)], False),
    (True, True, [("wait_for_single_acq_complete", 2500)], False),
    (True, False, [("wait_for_single_acq_complete", 2500), ("force_trigger",), ("wait_acquisition_complete", 2500)], True),
])
def test_the_calls_are_the_generated_ones_with_the_same_timeout(force_on_timeout, first_wait, expected, forced):
    sc, calls = _spied(first_wait)
    assert sc.acquire(timeout_ms=2500, force_on_timeout=force_on_timeout) is forced
    assert calls == expected


def test_the_defaults_wait_ten_seconds_without_forcing():
    sc, calls = _spied(False)
    assert sc.acquire() is False
    assert calls == [("wait_acquisition_complete", 10000)]
