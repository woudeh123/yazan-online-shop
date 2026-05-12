"""Unit tests for product CRUD admin gates.

The admin group is the only barrier preventing arbitrary product writes.
A regression here = anyone can mutate the catalog, so this file pins the
403 path for every write endpoint.

Read endpoints (`list_products`, `get_product`, `related_products`) are
deliberately public and are covered in `test_products_crud.py`.
"""

from __future__ import annotations

import pytest

from tests.helpers import make_event


@pytest.mark.unit
@pytest.mark.products
def test_create_product_rejects_non_admin(dynamodb_tables):
    """
    Why: an authenticated-but-not-admin user must not be able to
    create products. The gate lives in the handler (Cognito does
    not enforce groups, only emits them).
    """
    # Arrange
    from products.create_product import handler

    event = make_event(
        body={"name": "x", "price": 1, "description": "d"},
        user_id="u1",
        groups=[],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 403


@pytest.mark.unit
@pytest.mark.products
def test_delete_product_rejects_non_admin(dynamodb_tables):
    """Why: non-admin must not be able to delete catalog rows."""
    # Arrange
    from products.delete_product import handler

    event = make_event(
        path_params={"id": "x"},
        user_id="u1",
        groups=[],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 403


@pytest.mark.unit
@pytest.mark.products
def test_update_product_rejects_non_admin(dynamodb_tables):
    """Why: non-admin must not be able to mutate catalog rows."""
    # Arrange
    from products.update_product import handler

    event = make_event(
        path_params={"id": "x"},
        body={"name": "x", "price": 1},
        user_id="u1",
        groups=[],
    )

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 403
