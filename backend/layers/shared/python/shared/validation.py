"""Lightweight input validation helpers — strict types, length caps, enums.

Used at every Lambda boundary to keep malicious / malformed input out of
DynamoDB writes, SES sends, and outbound HTTP.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import Any


class ValidationError(ValueError):
    """Raised when input fails validation. Caller maps to 400 response."""


_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_TRACKING_RE = re.compile(r"^[A-Za-z0-9\-]{4,40}$")
_CARRIER_RE = re.compile(r"^[A-Za-z0-9 .\-]{2,40}$")


def require_str(value: Any, field: str, max_len: int = 200, allow_empty: bool = False) -> str:
    if value is None:
        if allow_empty:
            return ""
        raise ValidationError(f"{field} is required")
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    s = value.strip()
    if not s and not allow_empty:
        raise ValidationError(f"{field} is required")
    if len(s) > max_len:
        raise ValidationError(f"{field} too long (max {max_len} chars)")
    return s


def require_email(value: Any, field: str = "email") -> str:
    s = require_str(value, field, max_len=254)
    if not _EMAIL_RE.match(s):
        raise ValidationError(f"{field} must be a valid email")
    return s.lower()


def require_int(value: Any, field: str, min_val: int = 0, max_val: int = 10_000) -> int:
    try:
        i = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be an integer")
    if i < min_val or i > max_val:
        raise ValidationError(f"{field} must be between {min_val} and {max_val}")
    return i


def require_decimal(value: Any, field: str, min_val: float = 0, max_val: float = 1_000_000) -> Decimal:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{field} must be a number")
    if d < Decimal(str(min_val)) or d > Decimal(str(max_val)):
        raise ValidationError(f"{field} must be between {min_val} and {max_val}")
    return d


def require_enum(value: Any, field: str, allowed: list[str]) -> str:
    s = require_str(value, field, max_len=64)
    if s not in allowed:
        raise ValidationError(f"{field} must be one of: {', '.join(allowed)}")
    return s


def optional_tracking_number(value: Any, field: str = "trackingNumber") -> str:
    if value is None or value == "":
        return ""
    s = require_str(value, field, max_len=40)
    if not _TRACKING_RE.match(s):
        raise ValidationError(f"{field} must be 4–40 chars (letters, digits, dashes)")
    return s


def optional_carrier(value: Any, field: str = "carrier") -> str:
    if value is None or value == "":
        return ""
    s = require_str(value, field, max_len=40)
    if not _CARRIER_RE.match(s):
        raise ValidationError(f"{field} must be 2–40 chars (letters, digits, spaces, .-)")
    return s


def optional_str(value: Any, field: str, max_len: int = 1000) -> str:
    if value is None or value == "":
        return ""
    return require_str(value, field, max_len=max_len, allow_empty=True)
