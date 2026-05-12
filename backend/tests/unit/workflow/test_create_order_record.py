"""Unit tests for workflow.create_order_record — float→Decimal coercion + optional fields."""

import importlib
from decimal import Decimal

import boto3
from moto import mock_aws


def _setup_orders_table():
    dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")
    dynamodb.create_table(
        TableName="test-orders",
        KeySchema=[
            {"AttributeName": "userId", "KeyType": "HASH"},
            {"AttributeName": "orderId", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "userId", "AttributeType": "S"},
            {"AttributeName": "orderId", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    return dynamodb


def _payload(**overrides):
    base = {
        "userId": "u1",
        "orderId": "o1",
        "items": [{"productId": "p1", "name": "X", "price": 50.0, "quantity": 2}],
        "customer": {"email": "x@y.de"},
        "subtotal": 100.0,
        "shipping": 0.0,
        "total": 100.0,
        "paymentMethod": "paypal",
        "createdAt": "2026-01-01T00:00:00Z",
    }
    base.update(overrides)
    return base


@mock_aws
def test_writes_order_record_with_decimal_amounts():
    dynamodb = _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    result = cor.handler(_payload(), None)
    assert result["paymentStatus"] == "paid"
    assert result["orderStatus"] == "paid"

    item = dynamodb.Table("test-orders").get_item(Key={"userId": "u1", "orderId": "o1"})["Item"]
    # Floats were coerced through Decimal — DDB would have crashed otherwise.
    assert isinstance(item["total"], Decimal)
    assert item["total"] == Decimal("100.0")


@mock_aws
def test_optional_paypal_fields_only_set_when_present():
    _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    payload = _payload(paypalOrderId=None, paypalCaptureId=None, paypalCaptureStatus=None)
    result = cor.handler(payload, None)
    assert result["paypalOrderId"] is None


@mock_aws
def test_paypal_fields_written_when_present():
    dynamodb = _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    payload = _payload(
        paypalOrderId="PP-1",
        paypalCaptureId="CAP-1",
        paypalCaptureStatus="COMPLETED",
    )
    cor.handler(payload, None)
    item = dynamodb.Table("test-orders").get_item(Key={"userId": "u1", "orderId": "o1"})["Item"]
    assert item["paypalOrderId"] == "PP-1"
    assert item["paypalCaptureId"] == "CAP-1"
