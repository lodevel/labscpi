"""Brand-agnostic signal generator with drop-in brand adapters."""

from __future__ import annotations

import importlib
import pkgutil

from .base import (
    _ADAPTERS,
    AmplitudeUnit,
    BaseAdapter,
    BrandAdapter,
    ChannelError,
    Load,
    NotConnectedError,
    NotSupportedError,
    SCPIError,
    SequenceStep,
    SignalGeneratorError,
    Waveform,
)


def pick_adapter(idn: str) -> type[BaseAdapter]:
    """Select the most specific adapter for the vendor and model in *IDN?."""
    vendor, _, remaining = idn.upper().partition(",")
    model = remaining.partition(",")[0].strip()
    matches = [
        adapter for adapter in _ADAPTERS if adapter.matches(vendor.strip(), model)
    ]
    matches = [adapter for adapter in matches if adapter.MODEL_PATTERNS] or matches
    leaf = next(
        (
            adapter
            for adapter in matches
            if all(issubclass(adapter, other) for other in matches)
        ),
        None,
    )
    return leaf if leaf is not None else BaseAdapter


# Import sibling modules so BrandAdapter.__init_subclass__ registers each class.
for _mod in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{_mod.name}")

from .facade import SignalGenerator

__all__ = [
    "AmplitudeUnit",
    "BaseAdapter",
    "BrandAdapter",
    "ChannelError",
    "Load",
    "NotConnectedError",
    "NotSupportedError",
    "SCPIError",
    "SequenceStep",
    "SignalGenerator",
    "SignalGeneratorError",
    "Waveform",
    "pick_adapter",
]
