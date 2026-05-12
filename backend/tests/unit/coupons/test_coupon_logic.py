"""Unit tests for `shared.coupons` - pure discount math.

These functions are the **single source of truth** for what a customer
pays - the same `discount_for` runs at checkout-preview, PayPal-create
and order-create. A regression here means the price the customer sees
diverges from the price PayPal is charged for.

No DynamoDB involved - the table accessors are tested elsewhere.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from shared.coupons import coupon_is_active, discount_for, normalize_code


# =========================================================================
# normalize_code
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_normalize_code_uppercases_and_trims():
    """
    Why: code is the DynamoDB partition key. Normalizing prevents
    case-collisions (`save10` vs `SAVE10`).
    """
    # Arrange / Act / Assert
    assert normalize_code("  save10  ") == "SAVE10"


@pytest.mark.unit
@pytest.mark.coupons
def test_normalize_code_converts_none_to_empty():
    """Why: `None` -> "" lets callers do truthy checks without raising."""
    # Arrange / Act / Assert
    assert normalize_code(None) == ""


@pytest.mark.unit
@pytest.mark.coupons
def test_normalize_code_caps_at_32_chars():
    """
    Why: enforces the storage-side max. A 100-char code submitted by
    a tampered client must be truncated, not crash the put_item.
    """
    # Arrange / Act / Assert
    assert len(normalize_code("a" * 100)) == 32


# =========================================================================
# coupon_is_active
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_rejects_none_coupon():
    """
    Why: a missing row from DDB must yield a human-readable rejection
    reason (shown to customers in German).
    """
    # Arrange / Act
    ok, reason = coupon_is_active(None)

    # Assert
    assert ok is False
    assert reason  # human-readable message


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_returns_true_when_no_constraints():
    """Why: bare-bones coupon with no expiry/limit is always active."""
    # Arrange
    coupon = {"type": "percent", "value": 10}

    # Act / Assert
    assert coupon_is_active(coupon) == (True, None)


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_accepts_future_expiry():
    """Why: future `expiresAt` must keep the coupon active."""
    # Arrange
    future = (
        datetime.now(timezone.utc) + timedelta(days=1)
    ).isoformat()

    # Act
    ok, _ = coupon_is_active({"expiresAt": future})

    # Assert
    assert ok is True


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_rejects_past_expiry():
    """
    Why: expired coupon must surface the German reason
    ("abgelaufen") so the checkout UI can show it verbatim.
    """
    # Arrange
    past = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).isoformat()

    # Act
    ok, reason = coupon_is_active({"expiresAt": past})

    # Assert
    assert ok is False
    assert "abgelaufen" in (reason or "").lower()


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_treats_malformed_expiry_as_unbounded():
    """
    Why: don't crash on garbage from DDB. Treating malformed dates
    as "no expiry" is the safer default - the admin can fix the row.
    """
    # Arrange
    coupon = {"expiresAt": "not-a-date"}

    # Act
    ok, _ = coupon_is_active(coupon)

    # Assert
    assert ok is True


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_rejects_max_uses_exhausted():
    """
    Why: enforces single-use coupons (newsletter `WELCOME-*` codes)
    on the server side - never trust the client.
    """
    # Arrange
    coupon = {"maxUses": 5, "usedCount": 5}

    # Act
    ok, _ = coupon_is_active(coupon)

    # Assert
    assert ok is False


@pytest.mark.unit
@pytest.mark.coupons
def test_coupon_is_active_allows_one_more_use_at_max_minus_one():
    """Why: boundary check - the 5th use of a maxUses=5 coupon is valid."""
    # Arrange
    coupon = {"maxUses": 5, "usedCount": 4}

    # Act
    ok, _ = coupon_is_active(coupon)

    # Assert
    assert ok is True


# =========================================================================
# discount_for
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_percent_applies_percentage():
    """Why: 10% of 200 EUR = 20 EUR exactly."""
    # Arrange
    coupon = {"type": "percent", "value": 10}

    # Act / Assert
    assert discount_for(coupon, Decimal("200")) == Decimal("20.00")


@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_percent_rounds_to_cents():
    """
    Why: PayPal rejects orders where breakdown does not sum to cents
    exactly. The math must round to 2 decimals.
    """
    # Arrange
    coupon = {"type": "percent", "value": 33}

    # Act / Assert
    assert discount_for(coupon, Decimal("99.99")) == Decimal("33.00")


@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_fixed_subtracts_flat_amount():
    """Why: fixed-15 on a 100 cart = exactly 15 off."""
    # Arrange
    coupon = {"type": "fixed", "value": 15}

    # Act / Assert
    assert discount_for(coupon, Decimal("100")) == Decimal("15")


@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_unknown_type_returns_zero():
    """
    Why: a coupon row with `type=buy-one-get-one` (admin typo) must
    not blow up - degrade to 0 discount.
    """
    # Arrange
    coupon = {"type": "buy-one-get-one", "value": 50}

    # Act / Assert
    assert discount_for(coupon, Decimal("100")) == Decimal("0")


@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_caps_at_subtotal():
    """
    Why: a fixed-100 coupon on a 50 cart must give 50 off, not 100.
    Otherwise the order total goes negative and PayPal rejects.
    """
    # Arrange
    coupon = {"type": "fixed", "value": 100}

    # Act / Assert
    assert discount_for(coupon, Decimal("50")) == Decimal("50")


@pytest.mark.unit
@pytest.mark.coupons
def test_discount_for_clamps_negative_value_to_zero():
    """
    Why: a negative value in DDB (admin typo, data corruption) must
    not result in a price *increase*. Clamp to 0.
    """
    # Arrange
    coupon = {"type": "fixed", "value": -10}

    # Act / Assert
    assert discount_for(coupon, Decimal("100")) == Decimal("0")
