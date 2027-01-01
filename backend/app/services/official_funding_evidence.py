"""Defence-in-depth validation for compact official-page funding observations."""

import re

_CURRENCY_CODES = (
    "USD|EUR|GBP|XOF|FCFA|CFA|CAD|AUD|CHF|JPY|CNY|NGN|GHS|KES|ZAR"
)
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.,]\d{1,2})?"
_AMOUNT = re.compile(
    rf"^(?:{_CURRENCY_CODES}|\$|€|£|¥)\s+{_NUMBER}(?:\s+/\s+(?:month|year|week|day))?$",
    re.IGNORECASE,
)
_ALLOWED_SIGNALS = frozenset(
    {
        "full funding stated",
        "partial funding stated",
        "tuition support stated",
        "stipend support stated",
        "travel support stated",
        "accommodation support stated",
        "insurance support stated",
    }
)


def is_compact_official_funding_value(value: str) -> bool:
    """Accept only normalized financial amounts and the Akin funding vocabulary."""
    if not isinstance(value, str) or not value.strip() or len(value) > 240:
        return False
    parts = [part.strip() for part in value.split(";")]
    if not parts or any(not part for part in parts):
        return False
    return all(
        part.casefold() in _ALLOWED_SIGNALS or _AMOUNT.fullmatch(part) is not None
        for part in parts
    )


__all__ = ["is_compact_official_funding_value"]
