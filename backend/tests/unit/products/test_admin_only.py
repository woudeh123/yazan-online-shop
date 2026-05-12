"""Unit tests for product CRUD — admin-only enforcement.

The full happy path is already covered in the legacy tests/unit/test_products.py;
this file documents the security boundary explicitly so it cannot regress.
"""

from moto import mock_aws

from tests.conftest import make_event


@mock_aws
def test_create_product_rejects_non_admin(dynamodb_tables):
    from products.create_product import handler
    event = make_event(
        body={"name": "x", "price": 1, "description": "d"},
        user_id="u1",
        groups=[],
    )
    assert handler(event, None)["statusCode"] == 403


@mock_aws
def test_delete_product_rejects_non_admin(dynamodb_tables):
    from products.delete_product import handler
    event = make_event(path_params={"id": "x"}, user_id="u1", groups=[])
    assert handler(event, None)["statusCode"] == 403


@mock_aws
def test_update_product_rejects_non_admin(dynamodb_tables):
    from products.update_product import handler
    event = make_event(
        path_params={"id": "x"},
        body={"name": "x", "price": 1},
        user_id="u1",
        groups=[],
    )
    assert handler(event, None)["statusCode"] == 403
