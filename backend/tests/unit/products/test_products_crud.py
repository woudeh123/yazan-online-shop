"""Unit tests for product list / get / create / update / delete - happy
paths and the most common 4xx cases.

These complement `test_admin_only.py` (which pins the 403 boundary).
DynamoDB is mocked via moto using the shared `dynamodb_tables` fixture.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.helpers import decode_body, make_event, seed_product


# =========================================================================
# list_products
# =========================================================================
@pytest.mark.unit
@pytest.mark.products
def test_list_products_returns_empty_list_when_table_empty(dynamodb_tables):
    """
    Why: empty catalog must return 200 + `[]`, not 404. The SPA
    relies on the list endpoint always succeeding.
    """
    # Arrange
    from products.list_products import handler

    # Act
    response = handler(make_event(), None)

    # Assert
    assert response["statusCode"] == 200
    assert decode_body(response) == []


@pytest.mark.unit
@pytest.mark.products
def test_list_products_serializes_decimal_price(dynamodb_tables):
    """
    Why: DDB stores price as `Decimal`. The handler must coerce it
    to float over JSON or the SPA gets a string.
    """
    # Arrange
    table = dynamodb_tables.Table("test-products")
    seed_product(table, id="test-1", name="Test Laptop",
                 price=Decimal("999.99"))

    from products.list_products import handler

    # Act
    response = handler(make_event(), None)

    # Assert
    body = decode_body(response)
    assert response["statusCode"] == 200
    assert len(body) == 1
    assert body[0]["name"] == "Test Laptop"
    assert body[0]["price"] == 999.99


# =========================================================================
# get_product
# =========================================================================
@pytest.mark.unit
@pytest.mark.products
def test_get_product_returns_row_when_found(dynamodb_tables):
    """Why: typical product detail page load. 200 + full row."""
    # Arrange
    table = dynamodb_tables.Table("test-products")
    seed_product(table, id="test-1", name="Test Laptop",
                 price=Decimal("999.99"))

    from products.get_product import handler
    event = make_event(path_params={"id": "test-1"})

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert body["id"] == "test-1"
    assert body["name"] == "Test Laptop"


@pytest.mark.unit
@pytest.mark.products
def test_get_product_returns_404_when_missing(dynamodb_tables):
    """
    Why: deep-linking to a deleted product must 404, not 500. The
    SPA renders a friendly "not found" page.
    """
    # Arrange
    from products.get_product import handler
    event = make_event(path_params={"id": "nonexistent"})

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 404


# =========================================================================
# create_product (admin)
# =========================================================================
@pytest.mark.unit
@pytest.mark.products
def test_create_product_happy_path_as_admin(dynamodb_tables):
    """
    Why: admin creating a product is the canonical write path - 201
    plus a generated `id`. Failure here means the admin panel breaks.
    """
    # Arrange
    from products.create_product import handler
    event = make_event(
        body={
            "name": "New Laptop",
            "price": 1299.99,
            "images": ["https://example.com/new.jpg"],
            "description": "A brand new laptop",
            "category": "New",
        },
        user_id="admin-user",
        groups=["admin"],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 201
    body = decode_body(response)
    assert body["name"] == "New Laptop"
    assert "id" in body


# =========================================================================
# delete_product (admin)
# =========================================================================
@pytest.mark.unit
@pytest.mark.products
def test_delete_product_removes_row(dynamodb_tables):
    """
    Why: admin deleting a product removes it from the catalog AND
    from the table - verified via direct `get_item`.
    """
    # Arrange
    table = dynamodb_tables.Table("test-products")
    seed_product(table, id="del-1", name="To Delete",
                 price=Decimal("100"))

    from products.delete_product import handler
    event = make_event(
        path_params={"id": "del-1"},
        user_id="admin-user",
        groups=["admin"],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    item = table.get_item(Key={"id": "del-1"}).get("Item")
    assert item is None


# =========================================================================
# update_product (admin)
# =========================================================================
@pytest.mark.unit
@pytest.mark.products
def test_update_product_persists_new_values(dynamodb_tables):
    """
    Why: admin editing a product must change `name` and `price` in
    the same call. Verifies the update path end-to-end.
    """
    # Arrange
    table = dynamodb_tables.Table("test-products")
    seed_product(
        table,
        id="upd-1",
        name="Old Name",
        price=Decimal("500"),
        category="Old",
        description="Old desc",
    )

    from products.update_product import handler
    event = make_event(
        body={
            "name": "New Name",
            "price": 599.99,
            "images": [
                "https://images.unsplash.com/photo-test?w=600"
            ],
            "description": "New desc",
            "category": "New",
        },
        path_params={"id": "upd-1"},
        user_id="admin-user",
        groups=["admin"],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert body["name"] == "New Name"
    assert body["price"] == 599.99
