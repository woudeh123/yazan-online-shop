"""Tests for product Lambda functions."""

import json
from decimal import Decimal

from moto import mock_aws

from tests.conftest import make_event


@mock_aws
def test_list_products_empty(dynamodb_tables):
    from products.list_products import handler

    event = make_event()
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body == []


@mock_aws
def test_list_products_with_data(dynamodb_tables):
    # Insert a product
    table = dynamodb_tables.Table("test-products")
    table.put_item(
        Item={
            "id": "test-1",
            "name": "Test Laptop",
            "price": Decimal("999.99"),
            "image": "https://example.com/img.jpg",
            "description": "A test laptop",
            "category": "Test",
        }
    )

    from products.list_products import handler

    event = make_event()
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert len(body) == 1
    assert body[0]["name"] == "Test Laptop"
    assert body[0]["price"] == 999.99


@mock_aws
def test_get_product_found(dynamodb_tables):
    table = dynamodb_tables.Table("test-products")
    table.put_item(
        Item={
            "id": "test-1",
            "name": "Test Laptop",
            "price": Decimal("999.99"),
            "image": "https://example.com/img.jpg",
            "description": "A test laptop",
            "category": "Test",
        }
    )

    from products.get_product import handler

    event = make_event(path_params={"id": "test-1"})
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["id"] == "test-1"
    assert body["name"] == "Test Laptop"


@mock_aws
def test_get_product_not_found(dynamodb_tables):
    from products.get_product import handler

    event = make_event(path_params={"id": "nonexistent"})
    result = handler(event, None)

    assert result["statusCode"] == 404


@mock_aws
def test_create_product_as_admin(dynamodb_tables):
    from products.create_product import handler

    event = make_event(
        body={
            "name": "New Laptop",
            "price": 1299.99,
            "image": "https://example.com/new.jpg",
            "description": "A brand new laptop",
            "category": "New",
        },
        user_id="admin-user",
        groups=["admin"],
    )
    result = handler(event, None)

    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["name"] == "New Laptop"
    assert "id" in body


@mock_aws
def test_create_product_non_admin_forbidden(dynamodb_tables):
    from products.create_product import handler

    event = make_event(
        body={"name": "Laptop", "price": 999, "description": "desc"},
        user_id="regular-user",
        groups=[],
    )
    result = handler(event, None)

    assert result["statusCode"] == 403


@mock_aws
def test_delete_product_as_admin(dynamodb_tables):
    table = dynamodb_tables.Table("test-products")
    table.put_item(
        Item={
            "id": "del-1",
            "name": "To Delete",
            "price": Decimal("100"),
            "image": "",
            "description": "Will be deleted",
        }
    )

    from products.delete_product import handler

    event = make_event(
        path_params={"id": "del-1"},
        user_id="admin-user",
        groups=["admin"],
    )
    result = handler(event, None)

    assert result["statusCode"] == 200

    # Verify deleted
    item = table.get_item(Key={"id": "del-1"}).get("Item")
    assert item is None


@mock_aws
def test_update_product_as_admin(dynamodb_tables):
    table = dynamodb_tables.Table("test-products")
    table.put_item(
        Item={
            "id": "upd-1",
            "name": "Old Name",
            "price": Decimal("500"),
            "image": "old.jpg",
            "description": "Old desc",
            "category": "Old",
        }
    )

    from products.update_product import handler

    event = make_event(
        body={
            "name": "New Name",
            "price": 599.99,
            # Image URL whitelist now requires HTTPS from S3 or images.unsplash.com.
            "image": "https://images.unsplash.com/photo-test?w=600",
            "description": "New desc",
            "category": "New",
        },
        path_params={"id": "upd-1"},
        user_id="admin-user",
        groups=["admin"],
    )
    result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["name"] == "New Name"
    assert body["price"] == 599.99
