"""What initialize() sends, as docs/api says it: the identity query (with the session's usual
error check), then the adapter's own start-up step (the EA remote lock). Nothing that changes
the instrument's state: the driver sends nothing that sets an output or an input. The EA and Rigol identities
are in the shape the instruments really answer (the serials are made up)."""
from __future__ import annotations

from labscpi import Oscilloscope, eload_scpi, psu_scpi
from labscpi.oscilloscope.mocks import MockResourceManager, MockScopeResource

EA_FIRMWARE = "V2.05 15.10.2021 V3.09 31.08.2020 V1.0.2,"
IDN_EA_PS_9080 = f"EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T, 0000000001, {EA_FIRMWARE}"
IDN_EA_EL_9200 = f"EA Elektro-Automatik GmbH, EL 9200-36 DT, 0000000002, {EA_FIRMWARE}"
IDN_MSO5204 = "RIGOL TECHNOLOGIES,MSO5204,MS5A000000001,00.01.03.02.02"


class _Recording:
    """Mixed into a library fake: records every command it gets."""

    def write(self, cmd):
        self.sent = [*getattr(self, "sent", []), cmd]
        super().write(cmd)

    def query(self, cmd):
        self.sent = [*getattr(self, "sent", []), cmd]
        return super().query(cmd)


class _Supply(_Recording, psu_scpi.MockVisaResource): ...
class _Load(_Recording, eload_scpi.MockLoadResource): ...
class _Scope(_Recording, MockScopeResource): ...


def test_a_supply_is_asked_its_identity_then_the_ea_9080_is_locked_to_remote_and_nothing_else():
    resource = _Supply(IDN_EA_PS_9080)
    resource.state["out"][1], resource.state["v"][1] = True, 12.0       # as a previous run left it
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    assert not hasattr(resource, "sent")                                # connect() sends nothing
    psu.initialize()
    assert resource.sent == ["*IDN?", "SYST:ERR?", "SYST:LOCK ON", "SYST:ERR?"]
    assert (resource.state["out"][1], resource.state["v"][1]) == (True, 12.0)


def test_a_supply_with_no_start_up_step_is_only_asked_its_identity():
    resource = _Supply("KEYSIGHT TECHNOLOGIES,E36312A,MY00000001,2.1.0")
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    assert resource.sent == ["*IDN?", "SYST:ERR?"]


def test_a_load_is_asked_its_identity_then_the_ea_load_is_locked_to_remote_and_nothing_else():
    resource = _Load(IDN_EA_EL_9200)
    resource.state["inp"] = True                                        # as a previous run left it
    load = eload_scpi.ElectronicLoad("X", rm=eload_scpi.MockResourceManager(resource))
    load.connect()
    load.initialize()
    assert resource.sent == ["*IDN?", "SYST:ERR?", "SYST:LOCK 1", "SYST:ERR?"]
    assert resource.state["inp"] is True


def test_a_scope_is_only_asked_its_identity():
    resource = _Scope(IDN_MSO5204)
    sc = Oscilloscope("X", rm=MockResourceManager(resource))
    sc.connect()
    sc.initialize()
    assert resource.sent == ["*IDN?", "SYST:ERR?"]
