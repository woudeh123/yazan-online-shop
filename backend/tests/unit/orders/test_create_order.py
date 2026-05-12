"""Unit tests for `orders.create_order` - input validation, total math,
coupon application, Step Functions trigger.

PayPal is not touched in this Lambda (the workflow's `validate_payment`
is the PayPal-facing worker). Step Functions client is patched via
`mocker.patch("orders.create_order.sfn")`. DynamoDB is moto-backed.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.helpers import (
    customer_payload,
    decode_body,
    fake_sfn_execution,
    make_event,
    seed_product,
)


HANDLER_MODULE = "orders.create_order"


def _valid_order_body(**overrides):
    """Default `POST /orders` body. Overridable per test."""
    body = {
        "items": [{"id": "p1", "quantity": 1}],
        "customer": customer_payload(),
        "paymentMethod": "bank_transfer",
    }
    body.update(overrides)
    return body


# =========================================================================
# Auth
# =========================================================================
@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_unauthenticated(dynamodb_tables):
    """Why: missing JWT claims => 401 (handler defense-in-depth)."""
    # Arrange
    from orders.create_order import handler
    event = make_event(body={"items": [{"id": "p1"}]})

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 401


# =========================================================================
# Input validation
# =========================================================================
@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_missing_body(dynamodb_tables):
    """Why: no body => 400 with the "body required" message."""
    # Arrange
    from orders.create_order import handler
    event = make_event(user_id="u1")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_empty_items(dynamodb_tables):
    """Why: 0-item order is nonsensical."""
    # Arrange
    from orders.create_order import handler
    event = make_event(
        body={"items": [], "customer": customer_payload()},
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_too_many_items(dynamodb_tables):
    """
    Why: cap protects DDB row size + PayPal API list-limit. >50
    items must 400 before any product lookup.
    """
    # Arrange
    from orders.create_order import handler
    items = [{"id": f"p{i}"} for i in range(60)]
    event = make_event(
        body={"items": items, "customer": customer_payload()},
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_unknown_payment_method(dynamodb_tables):
    """
    Why: enum whitelist (`paypal` | `bank_transfer`). `crypto` etc
    must 400 - guarantees downstream code never sees an unexpected
    method.
    """
    # Arrange
    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "p1"}],
            "customer": customer_payload(),
            "paymentMethod": "crypto",
        },
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_invalid_customer_email(dynamodb_tables):
    """Why: SES would bounce - validate at the boundary."""
    # Arrange
    from orders.create_order import handler
    bad_customer = customer_payload(email="not-an-email")
    event = make_event(
        body={"items": [{"id": "p1"}], "customer": bad_customer},
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_returns_404_for_unknown_product(dynamodb_tables):
    """Why: tampered client passing a fake productId must 404."""
    # Arrange
    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "missing"}],
            "customer": customer_payload(),
        },
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 404


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_returns_409_when_stock_insufficient(dynamodb_tables):
    """
    Why: overselling = customer pays for a product we don't have.
    Stock check must reject with 409 + the German message.
    """
    # Arrange
    seed_product(dynamodb_tables.Table("test-products"), stock=1)
    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 5}],
            "customer": customer_payload(),
        },
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 409


# =========================================================================
# Total math
# =========================================================================
@pytest.mark.unit
@pytest.mark.orders
def test_create_order_computes_total_without_coupon(
    dynamodb_tables, mocker
):
    """
    Why: server recomputes total from DDB - never trust the client.
    A regression here lets tampered clients underpay.
    """
    # Arrange
    seed_product(
        dynamodb_tables.Table("test-products"),
        price=Decimal("250.00"),
        stock=10,
    )
    mock_sfn = mocker.patch(f"{HANDLER_MODULE}.sfn")
    mock_sfn.start_sync_execution.return_value = fake_sfn_execution()

    from orders.create_order import handler
    event = make_event(
        body=_valid_order_body(items=[{"id": "p1", "quantity": 2}]),
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 201
    body = decode_body(response)
    assert body["total"] == 500.0
    assert body["discount"] == 0
    # State transition: a successful response means the workflow was
    # actually triggered (this is the contract with Step Functions).
    assert mock_sfn.start_sync_execution.call_count == 1


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_applies_valid_coupon(dynamodb_tables, mocker):
    """
    Why: 10% off must be applied server-side and the order saved at
    the discounted total. Coupon usage counter is incremented best-effort.
    """
    # Arrange
    seed_product(
        dynamodb_tables.Table("test-products"),
        price=Decimal("100.00"),
        stock=10,
    )
    fake_coupon = {"code": "SAVE10", "type": "percent", "value": 10}
    mocker.patch(
        f"{HANDLER_MODULE}.fetch_coupon", return_value=fake_coupon
    )
    mock_increment = mocker.patch(f"{HANDLER_MODULE}.increment_usage")
    mock_sfn = mocker.patch(f"{HANDLER_MODULE}.sfn")
    mock_sfn.start_sync_execution.return_value = fake_sfn_execution()

    from orders.create_order import handler
    event = make_event(
        body=_valid_order_body(couponCode="SAVE10"),
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 201
    body = decode_body(response)
    assert body["discount"] == 10
    assert body["total"] == 90.0
    # Side effect: coupon usage counter must be bumped exactly once
    # on a successful order (best-effort - errors there don't block).
    assert mock_increment.call_count == 1


@pytest.mark.unit
@pytest.mark.orders
def test_create_order_rejects_unknown_coupon(dynamodb_tables, mocker):
    """
    Why: a fake/expired coupon must surface as 400 with the German
    rejection reason from `coupon_is_active`.
    """
    # Arrange
    seed_product(dynamodb_tables.Table("test-products"))
    # fetch_coupon -> None means coupon_is_active returns (False, reason)
    mocker.patch(f"{HANDLER_MODULE}.fetch_coupon", return_value=None)

    from orders.create_order import handler
    event = make_event(
        body=_valid_order_body(couponCode="OLD"),
        user_id="u1",
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


# =========================================================================
# Step Functions failure path
# =========================================================================
@pytest.mark.unit
@pytest.mark.orders
def test_create_order_returns_500_when_workflow_start_fails(
    dynamodb_tables, mocker
):
    """
    Why: if Step Functions is down, the customer must see 500 (not
    201) so they don't think the order succeeded.
    """
    # Arrange
    seed_product(dynamodb_tables.Table("test-products"))
    mock_sfn = mocker.patch(f"{HANDLER_MODULE}.sfn")
    mock_sfn.start_sync_execution.side_effect = Exception("boom")

    from orders.create_order import handler
    event = make_event(body=_valid_order_body(), user_id="u1")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 500
