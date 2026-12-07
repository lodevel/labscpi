import logging
import re

import pytest
from labscpi import SignalGenerator
from labscpi.signal_generator import (
    BaseAdapter,
    BrandAdapter,
    ChannelError,
    Load,
    NotConnectedError,
    SCPIError,
    SignalGeneratorError,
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
    assert TG5012AAdapter.channel_count == 2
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
        before = list(resource.commands)
        with pytest.raises(ChannelError):
            device.output(2, True)
        assert resource.commands == before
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


@pytest.mark.parametrize("transport_error", [False, True])
def test_selftest_attempts_output_off_when_output_on_reports_failure(transport_error):
    resource = MockGeneratorResource()
    original_write = resource.write
    original_query = resource.query

    def write(command):
        original_write(command)
        if command == "OUTPUT ON":
            resource.status = "16"
            resource.error = "-108"

    def query(command):
        reply = original_query(command)
        if command == "*ESR?":
            resource.status = "0"
        if (
            command == "*OPC?"
            and transport_error
            and resource.commands[-2] == "OUTPUT ON"
        ):
            raise OSError("Serial timeout")
        return reply

    resource.write = write
    resource.query = query
    device = SignalGenerator("ASRL8::INSTR", rm=MockResourceManager(resource))
    device.connect()
    try:
        device.initialize()
        result = device.selftest_interface()
    finally:
        device.close()

    assert "OUTPUT OFF" in resource.commands[resource.commands.index("OUTPUT ON") + 1 :]
    if transport_error:
        assert result["calls"]["ch1.output_on"]["transport_error"]
        assert result["calls"]["ch1.output_off_unchecked"]["confirmed"] is False
        assert "ch1.set_waveform_square" not in result["calls"]
        assert resource.commands[-2:] == ["CHN 1", "OUTPUT OFF"]
    else:
        assert result["calls"]["ch1.output_on"]["error"] == "SCPIError"
        assert result["calls"]["ch1.output_off"]["ok"]
        assert result["features"]["ch1.is_output_on"] is False


def test_selftest_aborts_if_initial_output_off_is_refused():
    resource = MockGeneratorResource()
    original_write = resource.write

    def write(command):
        original_write(command)
        if command == "OUTPUT OFF":
            resource.status = "16"
            resource.error = "-108"

    resource.write = write
    device = SignalGenerator(
        "ASRL8::INSTR", rm=MockResourceManager(resource), defer_init_io=False
    )
    device.connect()
    try:
        result = device.selftest_interface()
    finally:
        device.close()

    assert result["calls"]["ch1.output_off_initial"]["error"] == "SCPIError"
    assert "OUTPUT ON" not in resource.commands
    assert not any(command.startswith("WAVE ") for command in resource.commands)


class CleanupResource(MockGeneratorResource):
    def __init__(self, idn="THURLBY THANDAR,TG5012A,serial,firmware"):
        super().__init__(idn)
        self.channel = 2
        self.refuse_select = False
        self.outputs = {
            "OUTPUT": {1: True, 2: True},
            "SYNCOUT": {1: True, 2: True},
        }

    def write(self, command):
        super().write(command)
        name, _, value = command.partition(" ")
        if name == "CHN":
            if self.refuse_select:
                self.status = "32"
            else:
                self.channel = int(value)
        elif name in self.outputs:
            self.outputs[name][self.channel] = value != "OFF"

    def query(self, command):
        reply = super().query(command)
        if command == "*ESR?":
            self.status = "0"
        return reply


def _generator_for_cleanup(resource, *, check_errors=True):
    device = SignalGenerator(
        "ASRL8::INSTR", rm=MockResourceManager(resource), check_errors=check_errors
    )
    device.connect()
    device.initialize()
    return device


def test_safe_off_clears_stale_status_and_leaves_other_outputs_alone():
    resource = CleanupResource()
    device = _generator_for_cleanup(resource)
    resource.status = "16"
    device.safe_off(1)
    assert resource.outputs["OUTPUT"] == {1: False, 2: True}
    assert resource.outputs["SYNCOUT"] == {1: True, 2: True}
    assert resource.commands[1] == "*ESR?"


@pytest.mark.parametrize("check_errors", [False, True])
def test_safe_off_checks_channel_selection_before_writing_off(check_errors):
    resource = CleanupResource()
    device = _generator_for_cleanup(resource, check_errors=check_errors)
    resource.refuse_select = True

    with pytest.raises(SCPIError, match="CHN 1"):
        device.safe_off(1)

    assert all(all(outputs.values()) for outputs in resource.outputs.values())
    assert "OUTPUT OFF" not in resource.commands
    assert "SYNCOUT OFF" not in resource.commands
    assert resource.commands.count("CHN 1") == 1


def test_one_channel_fallback_only_turns_off_the_main_output():
    resource = CleanupResource("ACME,UNKNOWN,serial,version")
    device = _generator_for_cleanup(resource)
    device.safe_off(1)

    assert resource.outputs["OUTPUT"][1] is False
    assert "SYNCOUT OFF" not in resource.commands


class _RefusesChannelOne(CleanupResource):
    """The cleanup generator refusing the selection of channel 1 alone."""

    def write(self, command):
        self.refuse_select = command == "CHN 1"
        super().write(command)


def test_safe_off_all_switches_off_every_channel_and_names_the_one_that_failed():
    """Owner OK 2026-12-07 (code tests' end): every channel of the model is tried, a failure
    named after all were (channel 2, left on by a phase, switched off all the same)."""
    resource = _RefusesChannelOne()
    device = _generator_for_cleanup(resource)
    with pytest.raises(SignalGeneratorError, match=r"^Channel 1 could not be switched off \(channel 1: .*CHN 1"):
        device.safe_off_all()
    assert resource.outputs["OUTPUT"] == {1: True, 2: False}


def test_safe_off_all_of_a_one_channel_generator_switches_its_one_channel_off():
    """A model no adapter lists: channel 1, the only one the generic adapter drives (a phase
    cannot have switched another on)."""
    resource = CleanupResource("ACME,UNKNOWN,serial,version")
    device = _generator_for_cleanup(resource)
    device.safe_off_all()
    assert resource.outputs["OUTPUT"] == {1: False, 2: True}
    assert "CHN 2" not in resource.commands


def test_safe_off_all_switches_off_every_channel_an_adapter_counts():
    """Review round 7: the channels are the adapter's channel_count and nothing else (a second
    flag kept a four-channel model adapter, added with its count as extend-local-labscpi says,
    to channels 1 and 2, its channels 3 and 4 left on). The count set on the generic adapter
    stands in for that model adapter."""
    resource = CleanupResource("ACME,UNKNOWN,serial,version")
    resource.outputs["OUTPUT"].update({3: True, 4: True})
    device = _generator_for_cleanup(resource)
    device._dev.channel_count = 4
    device.safe_off_all()
    assert resource.outputs["OUTPUT"] == {1: False, 2: False, 3: False, 4: False}
