"""Unit tests for orders.list_orders — per-user scoping and admin override."""

import json
from decimal import Decimal

from moto import mock_aws

from tests.conftest import make_event


@mock_aws
def test_user_sees_only_their_orders(dynamodb_tables):
    table = dynamodb_tables.Table("test-orders")
    table.put_item(Item={
        "userId": "user-A", "orderId": "o1",
        "total": Decimal("100"), "createdAt": "2026-01-01T00:00:00Z",
    })
    table.put_item(Item={
        "userId": "user-B", "orderId": "o2",
        "total": Decimal("200"), "createdAt": "2026-01-02T00:00:00Z",
    })

    from orders.list_orders import handler
    result = handler(make_event(user_id="user-A"), None)
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert len(body) == 1
    assert body[0]["orderId"] == "o1"


@mock_aws
def test_admin_sees_all_orders(dynamodb_tables):
    table = dynamodb_tables.Table("test-orders")
    table.put_item(Item={
        "userId": "user-A", "orderId": "o1",
        "total": Decimal("100"), "createdAt": "2026-01-01T00:00:00Z",
    })
    table.put_item(Item={
        "userId": "user-B", "orderId": "o2",
        "total": Decimal("200"), "createdAt": "2026-01-02T00:00:00Z",
    })

    from orders.list_orders import handler
    result = handler(make_event(user_id="admin", groups=["admin"]), None)
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert len(body) == 2
