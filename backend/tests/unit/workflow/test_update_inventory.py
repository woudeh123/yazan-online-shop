"""Unit tests for `workflow.update_inventory` - stock decrement + refund
flagging.

Three load-bearing behaviors:
  1. Happy decrement: stock goes down by exactly `quantity`.
  2. Stock-0 transition: the product row is DELETED (out-of-stock).
  3. Insufficient stock: order is flagged `needs_refund_out_of_stock`
     and the worker raises (Step Functions routes to the Fail state).

The module reads `PRODUCTS_TABLE` / `ORDERS_TABLE` at import time, so
we `importlib.reload` inside the moto context.
"""

from __future__ import annotations

import importlib
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws


def _setup_tables():
    """Provision Products + Orders tables inside the moto context."""
    dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")
    dynamodb.create_table(
        TableName="test-products",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "id", "AttributeType": "S"},
        ],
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


def _decrement_payload(product_id: str = "p1", quantity: int = 3):
    """Standard worker input shape."""
    return {
        "items": [{"productId": product_id, "quantity": quantity}],
        "userId": "u1",
        "orderId": "o1",
        "createdAt": "2026-01-01T00:00:00Z",
    }


# =========================================================================
@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow
@mock_aws
def test_update_inventory_decrements_stock_on_happy_path():
    """
    Why: the decrement uses a `ConditionExpression: stock >= qty`,
    so this is the only place that enforces the no-oversell invariant.
    """
    # Arrange
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={
            "id": "p1",
            "name": "Laptop",
            "price": Decimal("100"),
            "stock": 10,
        }
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    # Act
    result = ui.handler(_decrement_payload(quantity=3), None)

    # Assert
    assert result["updatedProducts"][0]["decremented"] == 3
    remaining = int(
        dynamodb.Table("test-products")
        .get_item(Key={"id": "p1"})["Item"]["stock"]
    )
    assert remaining == 7


@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow
@mock_aws
def test_update_inventory_deletes_product_when_stock_reaches_zero():
    """
    Why: sold-out SKUs are deleted from the catalog. Documented in
    /docs/technical-debt/risks.md as a known trade-off (analytics
    can't see what was previously sold-out).
    """
    # Arrange
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={
            "id": "p1",
            "name": "Laptop",
            "price": Decimal("100"),
            "stock": 2,
        }
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    # Act
    result = ui.handler(_decrement_payload(quantity=2), None)

    # Assert
    assert result["updatedProducts"][0]["deleted"] is True
    assert (
        dynamodb.Table("test-products")
        .get_item(Key={"id": "p1"})
        .get("Item")
        is None
    )


@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow
@mock_aws
def test_update_inventory_flags_order_and_raises_on_insufficient_stock():
    """
    Why: payment is already captured upstream. If stock check fails
    here we MUST flag the order so the admin sees it and refunds the
    customer. Raising routes the Step Function to its Fail state.
    """
    # Arrange
    dynamodb = _setup_tables()
    dynamodb.Table("test-products").put_item(
        Item={
            "id": "p1",
            "name": "Laptop",
            "price": Decimal("100"),
            "stock": 1,
        }
    )
    dynamodb.Table("test-orders").put_item(
        Item={
            "userId": "u1",
            "orderId": "o1",
            "orderStatus": "paid",
            "createdAt": "2026-01-01T00:00:00Z",
        }
    )

    import workflow.update_inventory as ui
    importlib.reload(ui)

    # Act / Assert: the worker raises
    with pytest.raises(Exception, match="Insufficient stock"):
        ui.handler(_decrement_payload(quantity=5), None)

    # Assert: the order has been flagged for refund
    order = dynamodb.Table("test-orders").get_item(
        Key={"userId": "u1", "orderId": "o1"}
    )["Item"]
    assert order["orderStatus"] == "needs_refund_out_of_stock"
    assert "Insufficient stock" in order["inventoryError"]
