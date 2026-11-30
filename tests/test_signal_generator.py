import logging
import re

import pytest
from labscpi import SignalGenerator
from labscpi.signal_generator import (
    BaseAdapter,
    BrandAdapter,
    Load,
    NotConnectedError,
    SCPIError,
    Waveform,
    pick_adapter,
)
from labscpi.signal_generator.aim_tti import TG5012AAdapter


class MockGeneratorResource:
    def __init__(self, idn="THURLBY THANDAR,TG5012A,serial,firmware"):
        self.idn = idn
        self.commands = []
        self.error = "0"
        self.status = "0"
        self.closed = False

    def write(self, command):
        self.commands.append(command)

    def query(self, command):
        self.commands.append(command)
        return {
            "*IDN?": self.idn,
            "*OPC?": "1",
            "*ESR?": self.status,
            "EER?": self.error,
        }[command]

    def close(self):
        self.closed = True


class MockResourceManager:
    def __init__(self, resource):
        self.resource = resource

    def open_resource(self, address):
        return self.resource


def test_tg5012a_selection_and_output_lifecycle():
    resource = MockGeneratorResource()
    device = SignalGenerator("ASRL8::INSTR", rm=MockResourceManager(resource))
    assert pick_adapter(resource.idn) is TG5012AAdapter
    assert TG5012AAdapter.output is BaseAdapter.output
    device.connect()
    assert resource.commands == []
    with pytest.raises(NotConnectedError):
        device.output(1, True)
    device.initialize()
    device.initialize()
    device.set_expected_load(2, Load.HIGH_Z)
    device.set_frequency(2, 500, waveform=Waveform.PULSE)
    device.output(2, True)
    device.close()
    device.close()
    assert resource.commands == [
        "*IDN?",
        "CHN 2",
        "*OPC?",
        "*ESR?",
        "ZLOAD OPEN",
        "*OPC?",
        "*ESR?",
        "CHN 2",
        "*OPC?",
        "*ESR?",
        "PULSFREQ 500",
        "*OPC?",
        "*ESR?",
        "CHN 2",
        "*OPC?",
        "*ESR?",
        "OUTPUT ON",
        "*OPC?",
        "*ESR?",
    ]
    assert resource.closed
    assert not device.is_connected


def test_unknown_model_warns_and_uses_generic_adapter(caplog):
    resource = MockGeneratorResource("THURLBY THANDAR,TG5011A,serial,firmware")
    device = SignalGenerator(
        "ASRL8::INSTR", rm=MockResourceManager(resource), defer_init_io=False
    )
    with caplog.at_level(logging.WARNING):
        device.connect()
    try:
        assert pick_adapter(resource.idn) is BaseAdapter
        assert "TG5011A" in caplog.text
        device.output(1, False)
        assert "OUTPUT OFF" in resource.commands
    finally:
        device.close()


def test_instrument_refusal_includes_the_failed_command():
    resource = MockGeneratorResource()
    device = SignalGenerator(
        "ASRL8::INSTR", rm=MockResourceManager(resource), defer_init_io=False
    )
    device.connect()
    try:
        resource.error = "0"
        original_write = resource.write

        def write(command):
            original_write(command)
            if command == "AMPL 1":
                resource.error = "-108"
                resource.status = "16"

        resource.write = write
        with pytest.raises(SCPIError, match="AMPL 1.*-108"):
            device.set_amplitude(1, 1)
    finally:
        device.close()


def test_model_match_precedes_unrelated_brand_default(monkeypatch):
    from labscpi.signal_generator import base

    monkeypatch.setattr(base, "_ADAPTERS", [])

    class AimTTiAdapter(BrandAdapter):
        brand = "THURLBY THANDAR"

    class AnotherModel(AimTTiAdapter):
        MODEL_PATTERNS = (re.compile(r"^TG9999$"),)

    # Include the separately registered shipped model and appended adapters.
    monkeypatch.setattr(
        "labscpi.signal_generator._ADAPTERS", [TG5012AAdapter, *base._ADAPTERS]
    )
    assert pick_adapter("THURLBY THANDAR,TG5012A") is TG5012AAdapter
    assert pick_adapter("THURLBY THANDAR,TG9999") is AnotherModel


def test_command_syntax_error_is_reported():
    resource = MockGeneratorResource()
    device = SignalGenerator(
        "ASRL8::INSTR", rm=MockResourceManager(resource), defer_init_io=False
    )
    device.connect()
    try:
        resource.status = "32"
        with pytest.raises(SCPIError, match="UNKNOWN.*syntax error"):
            device.write_raw("UNKNOWN")
        assert "EER?" not in resource.commands
    finally:
        device.close()


@pytest.mark.parametrize(
    ("reply", "expected"),
    [(b"#14\x00\n\r\xff", b"\x00\n\r\xff"), (b"#2+1x", None)],
)
def test_arbitrary_binary_read_uses_declared_length(reply, expected):
    from contextlib import nullcontext
    from io import BytesIO

    resource = MockGeneratorResource()
    resource.read_termination_context = nullcontext
    resource.read_bytes = BytesIO(reply).read
    device = SignalGenerator("ASRL8::INSTR", rm=MockResourceManager(resource))
    device.connect()
    try:
        device.initialize()
        if expected is None:
            with pytest.raises(SCPIError, match="Invalid binary length"):
                device.download_arbitrary(1)
        else:
            assert device.download_arbitrary(1) == expected
        assert resource.commands[-1] == "ARB1?"
    finally:
        device.close()
