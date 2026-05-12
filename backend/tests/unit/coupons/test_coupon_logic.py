"""Unit tests for shared.coupons — pure discount math. No DynamoDB."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.coupons import coupon_is_active, discount_for, normalize_code


class TestNormalizeCode:
    def test_uppercases_and_trims(self):
        assert normalize_code("  save10  ") == "SAVE10"

    def test_none_becomes_empty(self):
        assert normalize_code(None) == ""

    def test_caps_at_32_chars(self):
        assert len(normalize_code("a" * 100)) == 32


class TestCouponIsActive:
    def test_none_coupon_invalid(self):
        ok, reason = coupon_is_active(None)
        assert ok is False
        assert reason  # human-readable message

    def test_no_expiry_no_uses_is_active(self):
        assert coupon_is_active({"type": "percent", "value": 10}) == (True, None)

    def test_future_expiry_active(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        assert coupon_is_active({"expiresAt": future})[0] is True

    def test_past_expiry_rejected(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        ok, reason = coupon_is_active({"expiresAt": past})
        assert ok is False
        assert "abgelaufen" in (reason or "").lower()

    def test_malformed_expiry_treated_as_unbounded(self):
        # Don't crash on garbage from DDB — treat as active.
        assert coupon_is_active({"expiresAt": "not-a-date"})[0] is True

    def test_max_uses_exceeded_rejected(self):
        ok, _ = coupon_is_active({"maxUses": 5, "usedCount": 5})
        assert ok is False

    def test_max_uses_not_yet_reached(self):
        assert coupon_is_active({"maxUses": 5, "usedCount": 4})[0] is True


class TestDiscountFor:
    def test_percent_discount(self):
        assert discount_for({"type": "percent", "value": 10}, Decimal("200")) == Decimal("20.00")

    def test_percent_rounds_to_cents(self):
        assert discount_for({"type": "percent", "value": 33}, Decimal("99.99")) == Decimal("33.00")

    def test_fixed_discount(self):
        assert discount_for({"type": "fixed", "value": 15}, Decimal("100")) == Decimal("15")

    def test_unknown_type_zero(self):
        assert discount_for({"type": "buy-one-get-one", "value": 50}, Decimal("100")) == Decimal("0")

    def test_caps_at_subtotal_never_negative_order(self):
        # A fixed-100 coupon on a 50 cart should give 50 off, not 100.
        assert discount_for({"type": "fixed", "value": 100}, Decimal("50")) == Decimal("50")

    def test_negative_value_clamped_to_zero(self):
        assert discount_for({"type": "fixed", "value": -10}, Decimal("100")) == Decimal("0")
