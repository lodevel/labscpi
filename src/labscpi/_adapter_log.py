"""labscpi._adapter_log — the one line every driver logs once it picked its adapter.

Built only from what the selection already has: the adapter's class name and the vendor and
model fields of the instrument's ``*IDN?`` reply. The caller names its instrument family.
"""
from __future__ import annotations

import logging


def log_adapter(logger: logging.Logger, family: str, adapter: type, idn: str, *, generic: bool) -> None:
    """Say at INFO which adapter *family*'s driver picked for *idn*; the generic fallback
    (*generic*) names the maker no adapter knows, so an unsupported instrument is visible."""
    fields = [f.strip() for f in idn.split(",")]
    if generic:
        logger.info("%s: generic adapter (maker '%s' not known)", family, fields[0])
    else:
        logger.info("%s: adapter %s (%s)", family, adapter.__name__, ", ".join(fields[:2]))
