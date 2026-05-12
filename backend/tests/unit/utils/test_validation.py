"""Unit tests for shared.validation — pure input validators used at every Lambda boundary."""

from decimal import Decimal

import pytest

from shared.validation import (
    ValidationError,
    require_str,
    require_email,
    require_int,
    require_decimal,
    require_enum,
    optional_tracking_number,
    optional_carrier,
    optional_str,
)


class TestRequireStr:
    def test_trims_and_returns(self):
        assert require_str("  hello  ", "field") == "hello"

    def test_rejects_none(self):
        with pytest.raises(ValidationError):
            require_str(None, "field")

    def test_rejects_non_string(self):
        with pytest.raises(ValidationError):
            require_str(42, "field")

    def test_rejects_empty(self):
        with pytest.raises(ValidationError):
            require_str("   ", "field")

    def test_rejects_too_long(self):
        with pytest.raises(ValidationError):
            require_str("a" * 201, "field", max_len=200)

    def test_allow_empty_returns_empty(self):
        assert require_str(None, "field", allow_empty=True) == ""


class TestRequireEmail:
    def test_lowercased(self):
        assert require_email("USER@EXAMPLE.DE") == "user@example.de"

    def test_rejects_invalid(self):
        with pytest.raises(ValidationError):
            require_email("not-an-email")

    def test_rejects_missing_tld(self):
        with pytest.raises(ValidationError):
            require_email("user@host")


class TestRequireInt:
    def test_coerces_string(self):
        assert require_int("5", "qty") == 5

    def test_rejects_non_numeric(self):
        with pytest.raises(ValidationError):
            require_int("five", "qty")

    def test_enforces_min(self):
        with pytest.raises(ValidationError):
            require_int(0, "qty", min_val=1)

    def test_enforces_max(self):
        with pytest.raises(ValidationError):
            require_int(101, "qty", max_val=100)


class TestRequireDecimal:
    def test_returns_decimal(self):
        assert require_decimal("9.99", "price") == Decimal("9.99")

    def test_rejects_invalid(self):
        with pytest.raises(ValidationError):
            require_decimal("abc", "price")


class TestRequireEnum:
    def test_in_allowed(self):
        assert require_enum("paid", "status", ["paid", "shipped"]) == "paid"

    def test_rejects_outside_allowed(self):
        with pytest.raises(ValidationError):
            require_enum("unknown", "status", ["paid", "shipped"])


class TestOptionalTracking:
    def test_empty_returns_empty(self):
        assert optional_tracking_number(None) == ""
        assert optional_tracking_number("") == ""

    def test_valid_tracking_passes(self):
        assert optional_tracking_number("AB-1234") == "AB-1234"

    def test_rejects_special_chars(self):
        with pytest.raises(ValidationError):
            optional_tracking_number("AB$1234")


class TestOptionalCarrier:
    def test_valid_carrier(self):
        assert optional_carrier("DHL") == "DHL"

    def test_too_short_rejected(self):
        with pytest.raises(ValidationError):
            optional_carrier("D")


class TestOptionalStr:
    def test_empty_returns_empty(self):
        assert optional_str(None, "note") == ""
        assert optional_str("", "note") == ""

    def test_trims(self):
        assert optional_str("  note  ", "note") == "note"
