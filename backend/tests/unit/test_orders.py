"""Tests for order Lambda functions."""

import json
from decimal import Decimal
from unittest.mock import patch

from moto import mock_aws

from tests.conftest import make_event


@mock_aws
def test_create_order_success(dynamodb_tables):
    # Seed a product
    products_table = dynamodb_tables.Table("test-products")
    products_table.put_item(
        Item={
            "id": "p1",
            "name": "Test Laptop",
            "price": Decimal("999.99"),
            "image": "img.jpg",
            "description": "Test",
            "stock": 5,
        }
    )

    from orders.create_order import handler

    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": {
                "name": "Max Mustermann",
                "email": "max@test.de",
                "street": "Musterstr. 1",
                "zip": "10115",
                "city": "Berlin",
            },
            # paymentMethod whitelist now requires "bank_transfer" (not just "bank")
            "paymentMethod": "bank_transfer",
        },
        user_id="user-123",
    )

    with patch("orders.create_order.sfn") as mock_sfn:
        mock_sfn.start_sync_execution.return_value = {
            "executionArn": "arn:aws:states:eu-central-1:123456789012:execution:test:order-123",
            "status": "SUCCEEDED",
            "output": "{}",
        }
        result = handler(event, None)

    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["total"] == 999.99
    assert body["status"] == "confirmed"
    assert "orderId" in body


@mock_aws
def test_create_order_free_shipping(dynamodb_tables):
    products_table = dynamodb_tables.Table("test-products")
    products_table.put_item(
        Item={
            "id": "p1",
            "name": "Expensive Laptop",
            "price": Decimal("2000.00"),
            "image": "img.jpg",
            "description": "Test",
            "stock": 5,
        }
    )

    from orders.create_order import handler

    event = make_event(
        body={
            "items": [{"id": "p1", "quantity": 1}],
            "customer": {
                "name": "Max",
                "email": "max@test.de",
                "street": "Str 1",
                "zip": "10115",
                "city": "Berlin",
            },
        },
        user_id="user-123",
    )

    with patch("orders.create_order.sfn") as mock_sfn:
        mock_sfn.start_sync_execution.return_value = {
            "executionArn": "arn:aws:states:eu-central-1:123456789012:execution:test:order-123",
            "status": "SUCCEEDED",
            "output": "{}",
        }
        result = handler(event, None)

    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["total"] == 2000.0


@mock_aws
def test_create_order_missing_customer(dynamodb_tables):
    products_table = dynamodb_tables.Table("test-products")
    products_table.put_item(
        Item={
            "id": "p1",
            "name": "Laptop",
            "price": Decimal("999"),
            "image": "img.jpg",
            "description": "Test",
        }
    )

    from orders.create_order import handler

    event = make_event(
        body={
            "items": [{"id": "p1"}],
            "customer": {"name": "Max", "email": ""},
        },
        user_id="user-123",
    )
    result = handler(event, None)

    assert result["statusCode"] == 400


@mock_aws
def test_create_order_unauthorized(dynamodb_tables):
    from orders.create_order import handler

    event = make_event(body={"items": [{"id": "p1"}]})
    result = handler(event, None)

    assert result["statusCode"] == 401


@mock_aws
def test_list_orders_for_user(dynamodb_tables):
    orders_table = dynamodb_tables.Table("test-orders")
    orders_table.put_item(
        Item={
            "userId": "user-123",
            "orderId": "order-1",
            "total": Decimal("100"),
            "paymentStatus": "completed",
            "orderStatus": "confirmed",
            "createdAt": "2026-01-01T00:00:00Z",
        }
    )
    orders_table.put_item(
        Item={
            "userId": "user-456",
            "orderId": "order-2",
            "total": Decimal("200"),
            "paymentStatus": "pending",
            "orderStatus": "created",
            "createdAt": "2026-01-02T00:00:00Z",
        }
    )

    from orders.list_orders import handler

    event = make_event(user_id="user-123")
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert len(body) == 1
    assert body[0]["orderId"] == "order-1"


@mock_aws
def test_list_orders_admin_sees_all(dynamodb_tables):
    orders_table = dynamodb_tables.Table("test-orders")
    orders_table.put_item(
        Item={
            "userId": "user-123",
            "orderId": "order-1",
            "total": Decimal("100"),
            "createdAt": "2026-01-01T00:00:00Z",
        }
    )
    orders_table.put_item(
        Item={
            "userId": "user-456",
            "orderId": "order-2",
            "total": Decimal("200"),
            "createdAt": "2026-01-02T00:00:00Z",
        }
    )

    from orders.list_orders import handler

    event = make_event(user_id="admin-user", groups=["admin"])
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert len(body) == 2
