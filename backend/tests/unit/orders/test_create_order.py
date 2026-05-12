"""Unit tests for orders.create_order — input validation, totals, coupon application.

Step Functions is mocked. DynamoDB is mocked via moto. PayPal is not touched
(create_order itself doesn't call PayPal — the workflow's validate_payment does).
"""

import json
from decimal import Decimal
from unittest.mock import patch

from moto import mock_aws

from tests.conftest import make_event


def _seed_product(table, **overrides):
    item = {
        "id": "p1",
        "name": "Test Laptop",
        "price": Decimal("100.00"),
        "image": "img.jpg",
        "description": "Test",
        "stock": 5,
    }
    item.update(overrides)
    table.put_item(Item=item)


def _customer():
    return {
        "name": "Max",
        "email": "max@test.de",
        "street": "Str 1",
        "zip": "10115",
        "city": "Berlin",
    }


@mock_aws
def test_rejects_unauthenticated(dynamodb_tables):
    from orders.create_order import handler
    result = handler(make_event(body={"items": [{"id": "p1"}]}), None)
    assert result["statusCode"] == 401


@mock_aws
def test_rejects_missing_body(dynamodb_tables):
    from orders.create_order import handler
    event = make_event(user_id="u1")
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_rejects_empty_items(dynamodb_tables):
    from orders.create_order import handler
    event = make_event(body={"items": [], "customer": _customer()}, user_id="u1")
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_rejects_too_many_items(dynamodb_tables):
    from orders.create_order import handler
    items = [{"id": f"p{i}"} for i in range(60)]
    event = make_event(body={"items": items, "customer": _customer()}, user_id="u1")
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_rejects_unknown_payment_method(dynamodb_tables):
    from orders.create_order import handler
    event = make_event(
        body={"items": [{"id": "p1"}], "customer": _customer(), "paymentMethod": "crypto"},
        user_id="u1",
    )
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_rejects_invalid_customer_email(dynamodb_tables):
    from orders.create_order import handler
    bad_customer = {**_customer(), "email": "not-an-email"}
    event = make_event(body={"items": [{"id": "p1"}], "customer": bad_customer}, user_id="u1")
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_rejects_unknown_product(dynamodb_tables):
    from orders.create_order import handler
    event = make_event(
        body={"items": [{"id": "missing"}], "customer": _customer()},
        user_id="u1",
    )
    result = handler(event, None)
    assert result["statusCode"] == 404


@mock_aws
def test_rejects_insufficient_stock(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"), stock=1)
    from orders.create_order import handler
    event = make_event(
        body={"items": [{"id": "p1", "quantity": 5}], "customer": _customer()},
        user_id="u1",
    )
    result = handler(event, None)
    assert result["statusCode"] == 409


@mock_aws
def test_computes_total_without_coupon(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"), price=Decimal("250.00"), stock=10)
    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 2}],
            "customer": _customer(),
            "paymentMethod": "bank_transfer",
        },
        user_id="u1",
    )
    with patch("orders.create_order.sfn") as mock_sfn:
        mock_sfn.start_sync_execution.return_value = {"status": "SUCCEEDED", "output": "{}"}
        result = handler(event, None)
    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["total"] == 500.0
    assert body["discount"] == 0


@mock_aws
def test_applies_valid_coupon(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"), price=Decimal("100.00"), stock=10)

    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": _customer(),
            "paymentMethod": "bank_transfer",
            "couponCode": "SAVE10",
        },
        user_id="u1",
    )
    fake_coupon = {"code": "SAVE10", "type": "percent", "value": 10}
    with patch("orders.create_order.fetch_coupon", return_value=fake_coupon), \
         patch("orders.create_order.increment_usage"), \
         patch("orders.create_order.sfn") as mock_sfn:
        mock_sfn.start_sync_execution.return_value = {"status": "SUCCEEDED", "output": "{}"}
        result = handler(event, None)

    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["discount"] == 10
    assert body["total"] == 90.0


@mock_aws
def test_rejects_expired_coupon(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"))
    from orders.create_order import handler
    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": _customer(),
            "couponCode": "OLD",
        },
        user_id="u1",
    )
    with patch("orders.create_order.fetch_coupon", return_value=None):
        result = handler(event, None)
    # fetch_coupon=None → coupon_is_active returns (False, reason) → 400
    assert result["statusCode"] == 400


@mock_aws
def test_workflow_failure_returns_500(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"))
    from orders.create_order import handler
    event = make_event(
        body={"items": [{"id": "p1"}], "customer": _customer(), "paymentMethod": "bank_transfer"},
        user_id="u1",
    )
    with patch("orders.create_order.sfn") as mock_sfn:
        mock_sfn.start_sync_execution.side_effect = Exception("boom")
        result = handler(event, None)
    assert result["statusCode"] == 500
