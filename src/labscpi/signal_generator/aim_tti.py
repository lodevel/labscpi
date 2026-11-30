"""Aim-TTi signal generator adapters."""

import re

from .base import BrandAdapter


class TG5012AAdapter(BrandAdapter):
    """TG5012A uses the default signal generator commands."""

    brand = "THURLBY THANDAR"
    vendor_aliases = ("AIM-TTI",)
    MODEL_PATTERNS = (re.compile(r"^TG5012A$"),)
