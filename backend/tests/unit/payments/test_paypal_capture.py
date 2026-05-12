"""Unit tests for paypal.paypal_capture — ownership check, status mapping, idempotency.

PayPal HTTP is patched. DynamoDB is mocked via moto. Step Functions is patched.
"""

import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

from moto import mock_aws

from tests.conftest import make_event


def _seed_order(table, **overrides):
    item = {
        "userId": "user-1",
        "orderId": "order-1",
        "paypalOrderId": "PP-123",
        "paymentStatus": "pending",
        "orderStatus": "pending",
        "total": Decimal("100"),
        "items": [],
        "customer": {"email": "x@y.de"},
        "userEmail": "x@y.de",
        "subtotal": Decimal("100"),
        "shipping": Decimal("0"),
        "createdAt": "2026-01-01T00:00:00Z",
    }
    item.update(overrides)
    table.put_item(Item=item)


def _fake_capture_response(status="COMPLETED", capture_id="CAP-1"):
    resp = MagicMock()
    resp.json.return_value = {
        "status": status,
        "purchase_units": [{"payments": {"captures": [{"id": capture_id}]}}],
    }
    resp.raise_for_status.return_value = None
    return resp


@mock_aws
def test_unauthenticated_rejected(dynamodb_tables):
    from paypal.paypal_capture import handler
    event = make_event(body={"orderId": "o1", "paypalOrderId": "PP-1"})
    result = handler(event, None)
    assert result["statusCode"] == 401


@mock_aws
def test_missing_fields_rejected(dynamodb_tables):
    from paypal.paypal_capture import handler
    event = make_event(body={"orderId": "o1"}, user_id="u1")
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_order_belongs_to_other_user_returns_404(dynamodb_tables):
    _seed_order(dynamodb_tables.Table("test-orders"))
    from paypal.paypal_capture import handler
    event = make_event(
        body={"orderId": "order-1", "paypalOrderId": "PP-123"},
        user_id="someone-else",
    )
    result = handler(event, None)
    assert result["statusCode"] == 404


@mock_aws
def test_paypal_order_id_mismatch(dynamodb_tables):
    _seed_order(dynamodb_tables.Table("test-orders"))
    from paypal.paypal_capture import handler
    event = make_event(
        body={"orderId": "order-1", "paypalOrderId": "WRONG"},
        user_id="user-1",
    )
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_already_captured_rejected(dynamodb_tables):
    _seed_order(dynamodb_tables.Table("test-orders"), paymentStatus="completed")
    from paypal.paypal_capture import handler
    event = make_event(
        body={"orderId": "order-1", "paypalOrderId": "PP-123"},
        user_id="user-1",
    )
    result = handler(event, None)
    assert result["statusCode"] == 400


@mock_aws
def test_completed_capture_updates_order(dynamodb_tables):
    table = dynamodb_tables.Table("test-orders")
    _seed_order(table)
    from paypal.paypal_capture import handler

    event = make_event(
        body={"orderId": "order-1", "paypalOrderId": "PP-123"},
        user_id="user-1",
    )

    with patch("paypal.paypal_capture._get_paypal_access_token", return_value="tok"), \
         patch("paypal.paypal_capture.requests") as mock_requests, \
         patch("paypal.paypal_capture.sfn"):
        mock_requests.post.return_value = _fake_capture_response("COMPLETED")
        mock_requests.exceptions.RequestException = Exception
        result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["paymentStatus"] == "completed"
    assert body["orderStatus"] == "paid"

    updated = table.get_item(Key={"userId": "user-1", "orderId": "order-1"}).get("Item")
    assert updated["paymentStatus"] == "completed"
    assert updated["paypalCaptureId"] == "CAP-1"


@mock_aws
def test_non_completed_capture_marks_pending(dynamodb_tables):
    table = dynamodb_tables.Table("test-orders")
    _seed_order(table)
    from paypal.paypal_capture import handler

    event = make_event(
        body={"orderId": "order-1", "paypalOrderId": "PP-123"},
        user_id="user-1",
    )

    with patch("paypal.paypal_capture._get_paypal_access_token", return_value="tok"), \
         patch("paypal.paypal_capture.requests") as mock_requests, \
         patch("paypal.paypal_capture.sfn"):
        mock_requests.post.return_value = _fake_capture_response("PENDING")
        mock_requests.exceptions.RequestException = Exception
        result = handler(event, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["paymentStatus"] == "pending"
