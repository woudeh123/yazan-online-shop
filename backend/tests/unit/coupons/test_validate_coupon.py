"""Unit tests for the coupons.validate_coupon Lambda handler.

Mocks the shared coupon helpers — we are testing the handler's request
handling and response shape, not the discount math (that lives in
test_coupon_logic.py)."""

import json
from unittest.mock import patch

from tests.conftest import make_event


def _import_handler():
    from coupons.validate_coupon import handler
    return handler


class TestAuth:
    def test_rejects_unauthenticated(self):
        handler = _import_handler()
        result = handler(make_event(body={"code": "X", "subtotal": 100}), None)
        assert result["statusCode"] == 401


class TestInputValidation:
    def test_missing_code_rejected(self):
        handler = _import_handler()
        event = make_event(body={"subtotal": 100}, user_id="u1")
        result = handler(event, None)
        assert result["statusCode"] == 400

    def test_zero_subtotal_rejected(self):
        handler = _import_handler()
        event = make_event(body={"code": "SAVE10", "subtotal": 0}, user_id="u1")
        result = handler(event, None)
        assert result["statusCode"] == 400

    def test_non_numeric_subtotal_rejected(self):
        handler = _import_handler()
        event = make_event(body={"code": "SAVE10", "subtotal": "abc"}, user_id="u1")
        result = handler(event, None)
        assert result["statusCode"] == 400


class TestCouponLookup:
    @patch("coupons.validate_coupon.fetch_coupon", return_value=None)
    def test_unknown_code_returns_404(self, _fetch):
        handler = _import_handler()
        event = make_event(body={"code": "BAD", "subtotal": 100}, user_id="u1")
        result = handler(event, None)
        assert result["statusCode"] == 404

    @patch("coupons.validate_coupon.fetch_coupon", return_value={"type": "percent", "value": 10})
    def test_valid_returns_new_total(self, _fetch):
        handler = _import_handler()
        event = make_event(body={"code": "SAVE10", "subtotal": 200}, user_id="u1")
        result = handler(event, None)
        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["discount"] == 20
        assert body["newTotal"] == 180
