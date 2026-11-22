"""Oscilloscope.reset(): the device clear and the longer wait for the readiness ``*OPC?`` reach
the instrument. Both were asked of the session object, which has neither: the clear was never
sent and the readiness query waited with the normal timeout. They go through the session's
resource. The fake is the library's own (it has no device clear: one is added where the test
needs it); the identity is an MSO5204's (the serial is made up)."""
from __future__ import annotations

import pytest

from labscpi import Oscilloscope
from labscpi.oscilloscope import ScopeError
from labscpi.oscilloscope.mocks import MockResourceManager, MockScopeResource

IDN_MSO5204 = "RIGOL TECHNOLOGIES,MSO5204,MS5A000000001,00.01.03.02.02"


class _Scope(MockScopeResource):
    """The library's fake scope, recording what it is asked (not the session's own SYST:ERR?) and
    the timeout in force when a query is sent. *unanswered*: the log line of a query that times out."""

    def __init__(self, unanswered=None):
        super().__init__(IDN_MSO5204)
        self.log, self.unanswered = [], unanswered

    def write(self, cmd):
        self.log.append(cmd)
        super().write(cmd)

    def query(self, cmd):
        if cmd != "SYST:ERR?":
            self.log.append(f"{cmd} waits {self.timeout} ms")
        if self.log[-1] == self.unanswered:
            raise TimeoutError("no reply")
        return super().query(cmd)


class _ClearableScope(_Scope):
    def clear(self):
        self.log.append("device clear")


def _connected(resource):
    sc = Oscilloscope("USB0::MOCK::INSTR", rm=MockResourceManager(resource), timeout_ms=5000)
    sc.connect()
    sc.initialize()
    del resource.log[:]
    return sc


@pytest.mark.parametrize("args, readiness_wait", [((), 8000), ((12000,), 12000)])
def test_a_reset_sends_the_device_clear_and_waits_longer_for_the_readiness_query(args, readiness_wait):
    resource = _ClearableScope()
    _connected(resource).reset(*args)
    assert resource.log == [
        "device clear",
        "*RST", "*OPC? waits 5000 ms",                  # the session's own wait after a write
        "*CLS", "*OPC? waits 5000 ms",
        f"*OPC? waits {readiness_wait} ms",             # the readiness query
        ":SYSTem:ERRor? waits 5000 ms",
    ]
    assert resource.timeout == 5000                     # put back


def test_a_reset_puts_the_timeout_back_when_the_readiness_query_is_not_answered():
    resource = _ClearableScope(unanswered="*OPC? waits 8000 ms")
    with pytest.raises((ScopeError, TimeoutError)):
        _connected(resource).reset()
    assert "*OPC? waits 8000 ms" in resource.log
    assert resource.timeout == 5000


def test_a_resource_with_no_device_clear_is_reset_all_the_same():
    resource = _Scope()
    _connected(resource).reset()
    assert resource.log[:2] == ["*RST", "*OPC? waits 5000 ms"] and resource.log[-2] == "*OPC? waits 8000 ms"


def test_a_scope_timeout_above_the_asked_wait_is_not_shortened():
    resource = _ClearableScope()
    sc = Oscilloscope("USB0::MOCK::INSTR", rm=MockResourceManager(resource), timeout_ms=15000)
    sc.connect()
    sc.initialize()
    del resource.log[:]
    sc.reset()
    assert resource.log[-2] == "*OPC? waits 15000 ms" and resource.timeout == 15000
