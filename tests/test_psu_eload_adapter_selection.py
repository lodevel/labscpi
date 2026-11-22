"""Selection matrix for the PSU and e-load ``pick_adapter``.

The brand is decided on the vendor field, then only that brand's model
adapters are tried on the model field: a model adapter serves its own model
only, another model of the brand gets the brand's adapter, an unknown vendor
the generic one. The EA identities
are in the shape the instruments really answer (model field ``PS 9080-60 T``
and ``EL 9200-36 DT``, firmware list, trailing comma); the serials are made up.
"""
from __future__ import annotations

import pytest

from labscpi import eload_scpi, psu_scpi

EA_FIRMWARE = "V2.05 15.10.2021 V3.09 31.08.2020 V1.0.2,"
IDN_EA_PS_9080 = f"EA Elektro-Automatik GmbH & Co. KG, PS 9080-60 T, 0000000001, {EA_FIRMWARE}"
IDN_EA_EL_9200 = f"EA Elektro-Automatik GmbH, EL 9200-36 DT, 0000000002, {EA_FIRMWARE}"


@pytest.mark.parametrize(
    ("idn", "expected"),
    [
        pytest.param(IDN_EA_PS_9080, psu_scpi.EA9080Adapter, id="ea-ps-9080-60-t"),
        pytest.param("EA Elektro-Automatik GmbH & Co. KG, PS 9080-170 3U, 0000000003, V2.05", psu_scpi.EA9080Adapter, id="ea-ps-9080-170"),
        pytest.param("EA Elektro-Automatik GmbH & Co. KG, PS 2042-20 B, 0000000004, V1.01", psu_scpi.EAAdapter, id="ea-other-model"),
        # 9080 in the serial is not the 9080 model.
        pytest.param("EA Elektro-Automatik GmbH & Co. KG, PS 2042-20 B, 0000908000, V1.01", psu_scpi.EAAdapter, id="ea-other-model-9080-in-serial"),
        pytest.param("THURLBY THANDAR, CPX400DP, 000001, 1.00-1.00", psu_scpi.TTICPX400DPAdapter, id="tti-cpx400dp"),
        pytest.param("THURLBY THANDAR, CPX200DP, 000002, 1.00-1.00", psu_scpi.TTICPX200DPAdapter, id="tti-cpx200dp"),
        pytest.param("THURLBY THANDAR, QL355TP, 000003, 1.00-1.00", psu_scpi.AimTTiAdapter, id="tti-other-model"),
        pytest.param("AIM-TTI, QL355TP, 000004, 1.00-1.00", psu_scpi.AimTTiAdapter, id="aim-tti-other-model"),
        pytest.param("RIGOL TECHNOLOGIES,DP832,DP8C000000,00.01.00", psu_scpi.RigolAdapter, id="rigol-dp832"),
        pytest.param("Rohde&Schwarz,NGE103B,000005,1.54", psu_scpi.RohdeSchwarzAdapter, id="rs-nge103b"),
        pytest.param("KEYSIGHT TECHNOLOGIES,E36312A,MY00000001,2.1.0", psu_scpi.BaseAdapter, id="unknown-vendor"),
        pytest.param("", psu_scpi.BaseAdapter, id="empty-idn"),
        pytest.param("garbage-no-commas", psu_scpi.BaseAdapter, id="junk-idn"),
        pytest.param(IDN_EA_PS_9080.lower(), psu_scpi.EA9080Adapter, id="ea-ps-9080-lower-case"),
        # A model name of one brand under another vendor is not that model.
        pytest.param("RIGOL TECHNOLOGIES,DP9080,DP9A000001,00.01.00", psu_scpi.RigolAdapter, id="9080-under-rigol"),
        pytest.param("KEYSIGHT TECHNOLOGIES,N9080A,MY00000002,1.0", psu_scpi.BaseAdapter, id="9080-under-unknown-vendor"),
        pytest.param("SOMEONE, CPX400DP, 000006, 1.00", psu_scpi.BaseAdapter, id="cpx400dp-under-unknown-vendor"),
        # A brand's name outside the vendor field does not make the brand.
        pytest.param("RIGOL TECHNOLOGIES,DP832,TTI123,00.01.00", psu_scpi.RigolAdapter, id="tti-in-rigol-serial"),
        pytest.param("Rohde&Schwarz,NGE103B,EA-1,1.54", psu_scpi.RohdeSchwarzAdapter, id="ea-in-rs-serial"),
        pytest.param("KEYSIGHT TECHNOLOGIES,E36312A,TTI123,2.1.0", psu_scpi.BaseAdapter, id="tti-in-unknown-vendors-serial"),
        pytest.param("thurlby thandar, cpx400dp, 000007, 1.00-1.00", psu_scpi.TTICPX400DPAdapter, id="tti-cpx400dp-lower-case"),
    ],
)
def test_a_supply_gets_its_models_adapter_else_its_brands_else_the_generic_one(idn, expected):
    assert psu_scpi.pick_adapter(idn) is expected


@pytest.mark.parametrize(
    ("idn", "expected"),
    [
        pytest.param(IDN_EA_EL_9200, eload_scpi.EA_EL9000Adapter, id="ea-el-9200-36-dt"),
        pytest.param("EA-EL,EL9000,123456,1.00", eload_scpi.EA_EL9000Adapter, id="ea-el9000-no-space"),
        pytest.param("EA Elektro-Automatik GmbH, EL 3160-60 A, 0000000006, V1.01", eload_scpi.EAAdapter, id="ea-other-model"),
        pytest.param("ITECH Ltd., IT8511A+, 000007, 1.24", eload_scpi.BaseAdapter, id="unknown-vendor"),
        pytest.param("", eload_scpi.BaseAdapter, id="empty-idn"),
        pytest.param("garbage-no-commas", eload_scpi.BaseAdapter, id="junk-idn"),
        pytest.param("EA Elektro-Automatik GmbH, EL 3160-60 A, EL 9200, V1.01", eload_scpi.EAAdapter, id="ea-other-model-el-9200-in-serial"),
        pytest.param("ACME, MODEL 9000, 000008, 1.0", eload_scpi.BaseAdapter, id="el-9000-under-unknown-vendor"),
        pytest.param("ITECH Ltd., IT8511A+, EA-EL1, 1.24", eload_scpi.BaseAdapter, id="ea-in-unknown-vendors-serial"),
        pytest.param(IDN_EA_EL_9200.lower(), eload_scpi.EA_EL9000Adapter, id="ea-el-9200-lower-case"),
    ],
)
def test_a_load_gets_its_models_adapter_else_its_brands_else_the_generic_one(idn, expected):
    assert eload_scpi.pick_adapter(idn) is expected


@pytest.mark.parametrize("model", [psu_scpi.TTICPX400DPAdapter, psu_scpi.TTICPX200DPAdapter])
def test_a_cpx_adapter_takes_no_driving_method_from_its_brand(model):
    """The CPX speak their own command set: whatever the Aim-TTi brand adapter defines, they define too."""
    of_the_brand = {n for n in vars(psu_scpi.AimTTiAdapter) if not n.startswith("__")} - {"matches", "brand", "_models"}
    assert of_the_brand <= set(vars(model))


def test_a_supply_connected_as_the_real_9080_identity_is_driven_by_the_9080_adapter():
    resource = psu_scpi.MockVisaResource(IDN_EA_PS_9080)
    psu = psu_scpi.PowerSupply("X", rm=psu_scpi.MockResourceManager(resource))
    psu.connect()
    psu.initialize()
    assert type(psu._adapter) is psu_scpi.EA9080Adapter


def test_a_load_connected_as_the_real_el_9200_identity_is_driven_by_the_el_9000_adapter():
    resource = eload_scpi.MockLoadResource(IDN_EA_EL_9200)
    load = eload_scpi.ElectronicLoad("X", rm=eload_scpi.MockResourceManager(resource))
    load.connect()
    load.initialize()
    assert type(load._adapter) is eload_scpi.EA_EL9000Adapter
