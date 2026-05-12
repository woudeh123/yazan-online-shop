"""Unit tests for `orders.list_orders` - per-user scoping + admin override.

The scoping rule is **load-bearing**: a regression would expose every
customer's orders to every other customer. The admin path uses `scan`
(deliberate trade-off documented in /docs/technical-debt/scalability.md).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.helpers import decode_body, make_event


def _seed_two_orders(table):
    """Two orders belonging to different users (simplest scoping case)."""
    table.put_item(Item={
        "userId": "user-A",
        "orderId": "o1",
        "total": Decimal("100"),
        "createdAt": "2026-01-01T00:00:00Z",
    })
    table.put_item(Item={
        "userId": "user-B",
        "orderId": "o2",
        "total": Decimal("200"),
        "createdAt": "2026-01-02T00:00:00Z",
    })


@pytest.mark.unit
@pytest.mark.orders
def test_list_orders_scopes_to_authenticated_user(dynamodb_tables):
    """
    Why: a non-admin customer must only see their own orders.
    Implemented via `Query KeyConditionExpression: userId = :uid`.
    """
    # Arrange
    _seed_two_orders(dynamodb_tables.Table("test-orders"))
    from orders.list_orders import handler

    # Act
    response = handler(make_event(user_id="user-A"), None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert len(body) == 1
    assert body[0]["orderId"] == "o1"


@pytest.mark.unit
@pytest.mark.orders
def test_list_orders_returns_all_for_admin(dynamodb_tables):
    """
    Why: admins fall through to a `scan()` so the admin panel can
    show every order. Group membership = `admin`.
    """
    # Arrange
    _seed_two_orders(dynamodb_tables.Table("test-orders"))
    from orders.list_orders import handler

    # Act
    event = make_event(user_id="admin", groups=["admin"])
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert len(body) == 2
