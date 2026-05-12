"""Unit tests for `coupons.validate_coupon` Lambda handler.

Mocks `shared.coupons.fetch_coupon` so we're testing the handler's
request/response shape - the discount math itself is covered in
`test_coupon_logic.py`.

Auth note: the route is **JWT-gated on purpose** so anonymous bots
can't brute-force the coupon namespace.
"""

from __future__ import annotations

import pytest

from tests.helpers import decode_body, make_event


# Module path used for `mocker.patch(...)` calls below. Centralized so a
# future rename of the handler module only changes one constant.
HANDLER_MODULE = "coupons.validate_coupon"


def _import_handler():
    """Local-import so env vars from `aws_env` are in place first."""
    from coupons.validate_coupon import handler
    return handler


# =========================================================================
# Auth
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_rejects_unauthenticated_request():
    """
    Why: anonymous bots must not be able to enumerate the coupon
    namespace. Missing `sub` claim => 401.
    """
    # Arrange
    handler = _import_handler()
    event = make_event(body={"code": "X", "subtotal": 100})

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 401


# =========================================================================
# Input validation
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_rejects_missing_code():
    """Why: empty code = 400 with the validation message."""
    # Arrange
    handler = _import_handler()
    event = make_event(body={"subtotal": 100}, user_id="u1")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_rejects_zero_subtotal():
    """
    Why: a 0-subtotal cart cannot be discounted - 400 prevents a
    confusing 0/0 division in `discount_for`.
    """
    # Arrange
    handler = _import_handler()
    event = make_event(
        body={"code": "SAVE10", "subtotal": 0}, user_id="u1"
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_rejects_non_numeric_subtotal():
    """Why: `"abc"` is bad input - must be 400, not 500."""
    # Arrange
    handler = _import_handler()
    event = make_event(
        body={"code": "SAVE10", "subtotal": "abc"}, user_id="u1"
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


# =========================================================================
# Coupon lookup
# =========================================================================
@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_returns_404_for_unknown_code(mocker):
    """
    Why: unknown code surfaces as 404 with the German rejection
    message; the SPA displays it verbatim to the customer.
    """
    # Arrange
    mocker.patch(f"{HANDLER_MODULE}.fetch_coupon", return_value=None)
    handler = _import_handler()
    event = make_event(
        body={"code": "BAD", "subtotal": 100}, user_id="u1"
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 404


@pytest.mark.unit
@pytest.mark.coupons
def test_validate_coupon_returns_new_total_for_valid_code(mocker):
    """
    Why: customer sees the preview before paying. The handler must
    return the exact `discount` and `newTotal` that the order-create
    path will charge.
    """
    # Arrange
    mocker.patch(
        f"{HANDLER_MODULE}.fetch_coupon",
        return_value={"type": "percent", "value": 10},
    )
    handler = _import_handler()
    event = make_event(
        body={"code": "SAVE10", "subtotal": 200}, user_id="u1"
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert body["discount"] == 20
    assert body["newTotal"] == 180
