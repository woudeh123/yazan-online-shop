"""Unit tests for `shared.validation` - input validators used at every
Lambda boundary.

These guard against malformed input reaching DynamoDB/SES/PayPal. A bug
here surfaces as wrong status codes (500 instead of 400) or as crashed
DDB writes, so each validator gets a happy-path + a representative
failure mode.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from shared.validation import (
    ValidationError,
    optional_carrier,
    optional_str,
    optional_tracking_number,
    require_decimal,
    require_email,
    require_enum,
    require_int,
    require_str,
)


# =========================================================================
# require_str
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_require_str_trims_whitespace():
    """Why: customer-typed fields commonly come with stray spaces."""
    # Arrange / Act / Assert
    assert require_str("  hello  ", "field") == "hello"


@pytest.mark.unit
@pytest.mark.shared
def test_require_str_rejects_none():
    """Why: missing required fields must surface as 400, not 500."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_str(None, "field")


@pytest.mark.unit
@pytest.mark.shared
def test_require_str_rejects_non_string():
    """Why: a number where a string is expected = bad client. 400."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_str(42, "field")


@pytest.mark.unit
@pytest.mark.shared
def test_require_str_rejects_whitespace_only():
    """Why: `"   "` is functionally empty - must be rejected."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_str("   ", "field")


@pytest.mark.unit
@pytest.mark.shared
def test_require_str_rejects_when_over_max_length():
    """
    Why: max-length caps protect DynamoDB row size + email body size.
    Tested at exactly max+1 so off-by-one regressions surface.
    """
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_str("a" * 201, "field", max_len=200)


@pytest.mark.unit
@pytest.mark.shared
def test_require_str_allow_empty_returns_empty_string():
    """
    Why: optional fields (`note`, etc.) opt into `allow_empty=True`
    so handlers can normalize None -> "" without raising.
    """
    # Arrange / Act / Assert
    assert require_str(None, "field", allow_empty=True) == ""


# =========================================================================
# require_email
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_require_email_lowercases_result():
    """
    Why: email is used as DDB partition key in NewsletterTable -
    normalization prevents `USER@x.de` and `user@x.de` from creating
    two subscriber rows.
    """
    # Arrange / Act / Assert
    assert require_email("USER@EXAMPLE.DE") == "user@example.de"


@pytest.mark.unit
@pytest.mark.shared
def test_require_email_rejects_no_at_sign():
    """Why: malformed email = SES bounce. 400 before we try to send."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_email("not-an-email")


@pytest.mark.unit
@pytest.mark.shared
def test_require_email_rejects_missing_tld():
    """Why: SES rejects no-TLD addresses; reject early at the boundary."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_email("user@host")


# =========================================================================
# require_int
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_require_int_coerces_numeric_string():
    """
    Why: API Gateway gives us strings from query params - the
    validator must coerce them so handlers can do int math.
    """
    # Arrange / Act / Assert
    assert require_int("5", "qty") == 5


@pytest.mark.unit
@pytest.mark.shared
def test_require_int_rejects_non_numeric_string():
    """Why: `"five"` is bad input - must be 400, not 500."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_int("five", "qty")


@pytest.mark.unit
@pytest.mark.shared
def test_require_int_enforces_minimum():
    """Why: cart quantity must be >= 1; 0 is nonsensical."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_int(0, "qty", min_val=1)


@pytest.mark.unit
@pytest.mark.shared
def test_require_int_enforces_maximum():
    """Why: cap protects against huge integers exhausting DDB row size."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_int(101, "qty", max_val=100)


# =========================================================================
# require_decimal
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_require_decimal_returns_decimal_type():
    """
    Why: DynamoDB rejects floats. The validator must return a
    `Decimal` so handlers can pass it straight to `put_item`.
    """
    # Arrange / Act / Assert
    assert require_decimal("9.99", "price") == Decimal("9.99")


@pytest.mark.unit
@pytest.mark.shared
def test_require_decimal_rejects_non_numeric_string():
    """Why: `"abc"` is bad input - must be 400."""
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_decimal("abc", "price")


# =========================================================================
# require_enum
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_require_enum_accepts_listed_value():
    """Why: `paymentMethod` is enum-validated against the allowed list."""
    # Arrange / Act / Assert
    assert require_enum("paid", "status", ["paid", "shipped"]) == "paid"


@pytest.mark.unit
@pytest.mark.shared
def test_require_enum_rejects_unknown_value():
    """
    Why: arbitrary status strings would corrupt the lifecycle state
    machine. Strict allow-list, 400 on miss.
    """
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        require_enum("unknown", "status", ["paid", "shipped"])


# =========================================================================
# optional_tracking_number
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_optional_tracking_number_treats_empty_as_blank():
    """
    Why: not every status update has a tracking number (e.g.
    "delivered"). Empty -> "" without raising.
    """
    # Arrange / Act / Assert
    assert optional_tracking_number(None) == ""
    assert optional_tracking_number("") == ""


@pytest.mark.unit
@pytest.mark.shared
def test_optional_tracking_number_accepts_well_formed():
    """Why: DHL-style `AB-1234` is the typical happy case."""
    # Arrange / Act / Assert
    assert optional_tracking_number("AB-1234") == "AB-1234"


@pytest.mark.unit
@pytest.mark.shared
def test_optional_tracking_number_rejects_special_chars():
    """
    Why: tracking numbers go into the customer email body. Reject
    characters that could be used to inject markup.
    """
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        optional_tracking_number("AB$1234")


# =========================================================================
# optional_carrier
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_optional_carrier_accepts_known_value():
    """Why: `"DHL"` is the typical input from the admin form."""
    # Arrange / Act / Assert
    assert optional_carrier("DHL") == "DHL"


@pytest.mark.unit
@pytest.mark.shared
def test_optional_carrier_rejects_too_short():
    """
    Why: a 1-char carrier is almost certainly a typo and would render
    badly in the customer email. Reject early.
    """
    # Arrange / Act / Assert
    with pytest.raises(ValidationError):
        optional_carrier("D")


# =========================================================================
# optional_str
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_optional_str_treats_empty_as_blank():
    """Why: no-note path - empty input must yield empty output."""
    # Arrange / Act / Assert
    assert optional_str(None, "note") == ""
    assert optional_str("", "note") == ""


@pytest.mark.unit
@pytest.mark.shared
def test_optional_str_trims_whitespace():
    """Why: notes typed by humans have surrounding spaces."""
    # Arrange / Act / Assert
    assert optional_str("  note  ", "note") == "note"
