"""Unit tests for workflow.update_inventory — stock decrement + refund flagging.

DynamoDB is mocked via moto. The module reads PRODUCTS_TABLE/ORDERS_TABLE
at import time, so we re-import inside the test once the moto context is
active and env vars are set.
"""

import importlib
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws


def _setup_tables():
    dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")
    dynamodb.create_table(
        TableName="test-products",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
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


@mock_aws
def test_decrements_stock_on_happy_path():
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={"id": "p1", "name": "Laptop", "price": Decimal("100"), "stock": 10}
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    result = ui.handler(
        {"items": [{"productId": "p1", "quantity": 3}], "userId": "u1", "orderId": "o1",
         "createdAt": "2026-01-01T00:00:00Z"},
        None,
    )
    assert result["updatedProducts"][0]["decremented"] == 3
    remaining = int(dynamodb.Table("test-products").get_item(Key={"id": "p1"})["Item"]["stock"])
    assert remaining == 7


@mock_aws
def test_deletes_product_when_stock_reaches_zero():
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={"id": "p1", "name": "Laptop", "price": Decimal("100"), "stock": 2}
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    result = ui.handler(
        {"items": [{"productId": "p1", "quantity": 2}], "userId": "u1", "orderId": "o1",
         "createdAt": "2026-01-01T00:00:00Z"},
        None,
    )
    assert result["updatedProducts"][0]["deleted"] is True
    assert dynamodb.Table("test-products").get_item(Key={"id": "p1"}).get("Item") is None


@mock_aws
def test_insufficient_stock_flags_order_and_raises():
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={"id": "p1", "name": "Laptop", "price": Decimal("100"), "stock": 1}
    )
    dynamodb.Table("test-orders").put_item(
        Item={"userId": "u1", "orderId": "o1", "orderStatus": "paid",
              "createdAt": "2026-01-01T00:00:00Z"}
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    with pytest.raises(Exception, match="Insufficient stock"):
        ui.handler(
            {"items": [{"productId": "p1", "quantity": 5}], "userId": "u1", "orderId": "o1",
             "createdAt": "2026-01-01T00:00:00Z"},
            None,
        )

    order = dynamodb.Table("test-orders").get_item(
        Key={"userId": "u1", "orderId": "o1"}
    )["Item"]
    assert order["orderStatus"] == "needs_refund_out_of_stock"
    assert "Insufficient stock" in order["inventoryError"]
