"""initialize() says, in one INFO line on the driver's logger, which adapter it picked: the
adapter's class name with the vendor and model of the identity, or, for an unknown maker, the
generic adapter and the maker's name. Every family that picks adapters, through the real
initialize() over the library's own fakes; the serials are made up."""
from __future__ import annotations

import logging

import pytest

from labscpi import Oscilloscope, eload_scpi, psu_scpi
from labscpi.oscilloscope.mocks import MockResourceManager, MockScopeResource

EA_FIRMWARE = "V2.05 15.10.2021 V3.09 31.08.2020 V1.0.2,"


def _supply(idn):
    return psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(psu_scpi.MockVisaResource(idn)))


def _load(idn):
    return eload_scpi.ElectronicLoad("X", rm=eload_scpi.MockResourceManager(eload_scpi.MockLoadResource(idn)))


def _scope(idn):
    return Oscilloscope("X", rm=MockResourceManager(MockScopeResource(idn)))


@pytest.mark.parametrize(
    ("make", "idn", "line"),
    [
        pytest.param(_supply, "RIGOL TECHNOLOGIES,DP832,DP8C000000,00.01.00",
                     "power supply: adapter RigolAdapter (RIGOL TECHNOLOGIES, DP832)", id="supply-brand"),
        pytest.param(_supply, f"EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T, 0000000001, {EA_FIRMWARE}",
                     "power supply: adapter EA9080Adapter (EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T)",
                     id="supply-model"),
        pytest.param(_supply, "KEYSIGHT TECHNOLOGIES,E36312A,MY00000001,2.1.0",
                     "power supply: generic adapter (maker 'KEYSIGHT TECHNOLOGIES' not known)", id="supply-unknown"),
        pytest.param(_load, "EA Elektro-Automatik GmbH, EL 3160-60 A, 0000000006, V1.01",
                     "electronic load: adapter EAAdapter (EA Elektro-Automatik GmbH, EL 3160-60 A)", id="load-brand"),
        pytest.param(_load, f"EA Elektro-Automatik GmbH, EL 9200-36 DT, 0000000002, {EA_FIRMWARE}",
                     "electronic load: adapter EA_EL9000Adapter (EA Elektro-Automatik GmbH, EL 9200-36 DT)",
                     id="load-model"),
        pytest.param(_load, "ITECH Ltd., IT8511A+, 000007, 1.24",
                     "electronic load: generic adapter (maker 'ITECH Ltd.' not known)", id="load-unknown"),
        pytest.param(_scope, "RIGOL TECHNOLOGIES,MSO5204,MS5A000000001,00.01.03.02.02",
                     "oscilloscope: adapter RigolScope (RIGOL TECHNOLOGIES, MSO5204)", id="scope-brand"),
        pytest.param(_scope, "RIGOL TECHNOLOGIES,DS1054Z,DS1ZA000000001,00.04.04.SP4",
                     "oscilloscope: adapter RigolDS1000Z (RIGOL TECHNOLOGIES, DS1054Z)", id="scope-model"),
        pytest.param(_scope, "TEKTRONIX,MSO46,C000001,CF:91.1CT FV:1.44.3.433",
                     "oscilloscope: generic adapter (maker 'TEKTRONIX' not known)", id="scope-unknown"),
    ],
)
def test_initialize_logs_the_adapter_it_picked_once_at_info(make, idn, line, caplog):
    device = make(idn)
    device.connect()
    with caplog.at_level(logging.INFO, logger=device.logger.name):
        device.initialize()
    said = [r for r in caplog.records if r.levelno >= logging.INFO and r.name == device.logger.name]
    assert [(r.levelno, r.getMessage()) for r in said] == [(logging.INFO, line)]
