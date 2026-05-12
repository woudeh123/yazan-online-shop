"""Unit tests for `workflow.create_order_record` - the Step Functions
worker that upserts the order row after a successful PayPal capture.

Two load-bearing behaviors:
  1. Floats from the Step Function payload must be coerced to Decimal
     (DDB rejects floats - a regression here breaks every paid order).
  2. Optional `paypal*` fields are only written when present (so a
     bank-transfer order doesn't get bogus PayPal columns).

`importlib.reload` is needed because the module reads `ORDERS_TABLE`
at import time; reloading inside the moto context picks up the test env.
"""

from __future__ import annotations

import importlib
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws


def _setup_orders_table():
    """Create the Orders table inside the moto context.

    The schema matches `template.yaml` (composite PK userId+orderId,
    GSI orderId-index - GSI omitted here since this worker never reads
    via the GSI).
    """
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
    """Standard workflow payload as built by `paypal_capture`."""
    base = {
        "userId": "u1",
        "orderId": "o1",
        "items": [
            {
                "productId": "p1",
                "name": "X",
                "price": 50.0,
                "quantity": 2,
            },
        ],
        "customer": {"email": "x@y.de"},
        "subtotal": 100.0,
        "shipping": 0.0,
        "total": 100.0,
        "paymentMethod": "paypal",
        "createdAt": "2026-01-01T00:00:00Z",
    }
    base.update(overrides)
    return base


# =========================================================================
@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow  # importlib.reload bumps it past the "fast unit" budget
@mock_aws
def test_create_order_record_writes_decimal_amounts():
    """
    Why: incoming payload uses Python floats (Step Functions JSON).
    DDB rejects floats - the worker must coerce to Decimal before
    writing. A regression crashes every paid order.
    """
    # Arrange
    dynamodb = _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    # Act
    result = cor.handler(_payload(), None)

    # Assert
    assert result["paymentStatus"] == "paid"
    assert result["orderStatus"] == "paid"
    item = dynamodb.Table("test-orders").get_item(
        Key={"userId": "u1", "orderId": "o1"}
    )["Item"]
    assert isinstance(item["total"], Decimal)
    assert item["total"] == Decimal("100.0")


@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow
@mock_aws
def test_create_order_record_omits_paypal_fields_when_not_provided():
    """
    Why: bank-transfer orders have no PayPal IDs - the worker must
    not write empty/None columns for them.
    """
    # Arrange
    _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    payload = _payload(
        paypalOrderId=None,
        paypalCaptureId=None,
        paypalCaptureStatus=None,
    )

    # Act
    result = cor.handler(payload, None)

    # Assert
    assert result["paypalOrderId"] is None


@pytest.mark.unit
@pytest.mark.workflow
@pytest.mark.slow
@mock_aws
def test_create_order_record_writes_paypal_fields_when_provided():
    """
    Why: PayPal orders must persist the `paypalCaptureId` so admin
    refunds can call PayPal's refund API later.
    """
    # Arrange
    dynamodb = _setup_orders_table()
    import workflow.create_order_record as cor
    importlib.reload(cor)

    payload = _payload(
        paypalOrderId="PP-1",
        paypalCaptureId="CAP-1",
        paypalCaptureStatus="COMPLETED",
    )

    # Act
    cor.handler(payload, None)

    # Assert
    item = dynamodb.Table("test-orders").get_item(
        Key={"userId": "u1", "orderId": "o1"}
    )["Item"]
    assert item["paypalOrderId"] == "PP-1"
    assert item["paypalCaptureId"] == "CAP-1"
