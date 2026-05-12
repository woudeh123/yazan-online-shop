"""Unit tests for paypal.paypal_create — request payload shape, totals, coupon."""

import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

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


def _fake_paypal_order_response(order_id="PP-XYZ"):
    resp = MagicMock()
    resp.json.return_value = {"id": order_id}
    resp.raise_for_status.return_value = None
    return resp


@mock_aws
def test_unauthenticated_rejected(dynamodb_tables):
    from paypal.paypal_create import handler
    result = handler(make_event(body={"items": [{"id": "p1"}], "customer": _customer()}), None)
    assert result["statusCode"] == 401


@mock_aws
def test_creates_paypal_order_with_correct_total(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"), price=Decimal("50.00"), stock=10)
    from paypal.paypal_create import handler

    event = make_event(
        body={"items": [{"id": "p1", "quantity": 2}], "customer": _customer()},
        user_id="user-1",
    )

    with patch("paypal.paypal_create._get_paypal_access_token", return_value="tok"), \
         patch("paypal.paypal_create.requests") as mock_requests:
        mock_requests.post.return_value = _fake_paypal_order_response("PP-1")
        mock_requests.exceptions.RequestException = Exception
        result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["paypalOrderId"] == "PP-1"

    # Inspect the PayPal request body
    _, kwargs = mock_requests.post.call_args
    paypal_body = kwargs["json"]
    amount = paypal_body["purchase_units"][0]["amount"]
    assert amount["value"] == "100.00"
    assert amount["breakdown"]["item_total"]["value"] == "100.00"
    assert "discount" not in amount["breakdown"]


@mock_aws
def test_paypal_breakdown_includes_discount_when_coupon_applied(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"), price=Decimal("100.00"), stock=5)
    from paypal.paypal_create import handler

    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": _customer(),
            "couponCode": "SAVE10",
        },
        user_id="user-1",
    )

    fake_coupon = {"code": "SAVE10", "type": "percent", "value": 10}
    with patch("paypal.paypal_create.fetch_coupon", return_value=fake_coupon), \
         patch("paypal.paypal_create._get_paypal_access_token", return_value="tok"), \
         patch("paypal.paypal_create.requests") as mock_requests:
        mock_requests.post.return_value = _fake_paypal_order_response()
        mock_requests.exceptions.RequestException = Exception
        result = handler(event, None)

    assert result["statusCode"] == 200
    _, kwargs = mock_requests.post.call_args
    breakdown = kwargs["json"]["purchase_units"][0]["amount"]["breakdown"]
    assert breakdown["discount"]["value"] == "10.00"
    assert kwargs["json"]["purchase_units"][0]["amount"]["value"] == "90.00"


@mock_aws
def test_paypal_failure_marks_order_failed(dynamodb_tables):
    _seed_product(dynamodb_tables.Table("test-products"))
    from paypal.paypal_create import handler

    event = make_event(
        body={"items": [{"id": "p1", "quantity": 1}], "customer": _customer()},
        user_id="user-1",
    )

    import requests as real_requests
    with patch("paypal.paypal_create._get_paypal_access_token", return_value="tok"), \
         patch("paypal.paypal_create.requests") as mock_requests:
        mock_requests.post.side_effect = real_requests.exceptions.RequestException("net")
        mock_requests.exceptions.RequestException = real_requests.exceptions.RequestException
        result = handler(event, None)

    assert result["statusCode"] == 502
