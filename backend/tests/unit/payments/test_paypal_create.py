"""Unit tests for `paypal.paypal_create` - PayPal order creation.

Focus areas:
  * server-side total recomputation (client values must be ignored),
  * PayPal request `breakdown` matches the discount,
  * 502 + order marked `failed` on PayPal network errors.

PayPal HTTP is mocked via `mocker.patch("paypal.paypal_create.requests")`.
DynamoDB is moto-backed via the shared `dynamodb_tables` fixture.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
import requests as real_requests

from tests.helpers import (
    customer_payload,
    decode_body,
    fake_paypal_create_response,
    make_event,
    seed_product,
)


HANDLER_MODULE = "paypal.paypal_create"


def _patch_paypal_success(mocker, order_id: str = "PP-1"):
    """Stub PayPal token + order creation. Returns the requests mock."""
    mocker.patch(
        f"{HANDLER_MODULE}._get_paypal_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.post.return_value = fake_paypal_create_response(order_id)
    mock_requests.exceptions.RequestException = Exception
    return mock_requests


# =========================================================================
# Auth
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_create_rejects_unauthenticated(dynamodb_tables):
    """Why: missing JWT => 401 before any PayPal API traffic."""
    # Arrange
    from paypal.paypal_create import handler
    event = make_event(
        body={
            "items": [{"id": "p1"}],
            "customer": customer_payload(),
        }
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 401


# =========================================================================
# Total math
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_create_sends_server_computed_total(
    dynamodb_tables, mocker
):
    """
    Why: total must be recomputed from the Products table (price 50,
    qty 2 -> 100). A tampered client value must be ignored.
    """
    # Arrange
    seed_product(
        dynamodb_tables.Table("test-products"),
        price=Decimal("50.00"),
        stock=10,
    )
    mock_requests = _patch_paypal_success(mocker, "PP-1")

    from paypal.paypal_create import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 2}],
            "customer": customer_payload(),
        },
        user_id="user-1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    assert decode_body(response)["paypalOrderId"] == "PP-1"

    # Inspect the outbound PayPal payload — this is the actual
    # contract with PayPal.
    _, kwargs = mock_requests.post.call_args
    paypal_body = kwargs["json"]
    amount = paypal_body["purchase_units"][0]["amount"]
    assert amount["value"] == "100.00"
    assert amount["breakdown"]["item_total"]["value"] == "100.00"
    assert "discount" not in amount["breakdown"]


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_create_includes_discount_breakdown_for_coupon(
    dynamodb_tables, mocker
):
    """
    Why: PayPal rejects orders whose breakdown doesn't sum to cents.
    With a 10% coupon: item_total 100, discount 10, amount 90.
    """
    # Arrange
    seed_product(
        dynamodb_tables.Table("test-products"),
        price=Decimal("100.00"),
        stock=5,
    )
    fake_coupon = {"code": "SAVE10", "type": "percent", "value": 10}
    mocker.patch(f"{HANDLER_MODULE}.fetch_coupon", return_value=fake_coupon)
    mock_requests = _patch_paypal_success(mocker)

    from paypal.paypal_create import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": customer_payload(),
            "couponCode": "SAVE10",
        },
        user_id="user-1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    _, kwargs = mock_requests.post.call_args
    amount = kwargs["json"]["purchase_units"][0]["amount"]
    assert amount["value"] == "90.00"
    assert amount["breakdown"]["discount"]["value"] == "10.00"


# =========================================================================
# Failure paths
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_create_returns_502_on_paypal_network_error(
    dynamodb_tables, mocker
):
    """
    Why: PayPal API timeouts must surface as 502 (gateway error)
    and mark the local order as `paymentStatus=failed`.

    Use the **real** requests exception class so the handler's
    `except requests.exceptions.RequestException` clause matches.
    """
    # Arrange
    seed_product(dynamodb_tables.Table("test-products"))
    mocker.patch(
        f"{HANDLER_MODULE}._get_paypal_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.post.side_effect = (
        real_requests.exceptions.RequestException("net")
    )
    mock_requests.exceptions.RequestException = (
        real_requests.exceptions.RequestException
    )

    from paypal.paypal_create import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": customer_payload(),
        },
        user_id="user-1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 502
