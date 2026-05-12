"""Unit tests for `paypal.paypal_capture` - ownership check, PayPal
status mapping, idempotency, workflow trigger.

PayPal HTTP is mocked via `mocker.patch("paypal.paypal_capture.requests")`.
The Step Functions client is patched at module level. DynamoDB is moto-backed.

This handler runs AFTER the customer approves the PayPal popup - if it
is broken, the customer has paid but the order never records.
"""

from __future__ import annotations

import pytest

from tests.helpers import (
    decode_body,
    fake_paypal_capture_response,
    make_event,
    seed_order,
)


HANDLER_MODULE = "paypal.paypal_capture"


def _capture_event(
    user_id: str = "user-1",
    order_id: str = "order-1",
    paypal_order_id: str = "PP-123",
):
    """Standard capture request body + auth claims."""
    return make_event(
        body={"orderId": order_id, "paypalOrderId": paypal_order_id},
        user_id=user_id,
    )


def _patch_paypal_completed(mocker, capture_id: str = "CAP-1"):
    """Stub PayPal token + capture API to return COMPLETED.

    Also patches `requests.exceptions.RequestException` to a plain
    `Exception` class because the handler catches it explicitly.
    """
    mocker.patch(
        f"{HANDLER_MODULE}._get_paypal_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.post.return_value = fake_paypal_capture_response(
        "COMPLETED", capture_id
    )
    # The handler does `except requests.exceptions.RequestException`,
    # so the mocked module needs a real exception class to satisfy
    # `except` semantics when no error is actually raised.
    mock_requests.exceptions.RequestException = Exception
    return mock_requests


# =========================================================================
# Auth + input validation
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_rejects_unauthenticated(dynamodb_tables):
    """Why: missing JWT => 401 before any PayPal traffic."""
    # Arrange
    from paypal.paypal_capture import handler
    event = make_event(body={"orderId": "o1", "paypalOrderId": "PP-1"})

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 401


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_rejects_missing_required_fields(dynamodb_tables):
    """Why: both `orderId` and `paypalOrderId` are required - 400."""
    # Arrange
    from paypal.paypal_capture import handler
    event = make_event(body={"orderId": "o1"}, user_id="u1")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


# =========================================================================
# Ownership / idempotency
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_returns_404_for_other_users_order(dynamodb_tables):
    """
    Why: the lookup is keyed on (userId, orderId). A different user
    must NOT be able to capture someone else's order even if they
    know both IDs.
    """
    # Arrange
    seed_order(dynamodb_tables.Table("test-orders"))
    from paypal.paypal_capture import handler
    event = _capture_event(user_id="someone-else")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 404


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_rejects_mismatched_paypal_order_id(dynamodb_tables):
    """
    Why: defends against a client sending a stale/forged paypalOrderId.
    The stored ID is the truth.
    """
    # Arrange
    seed_order(dynamodb_tables.Table("test-orders"))
    from paypal.paypal_capture import handler
    event = _capture_event(paypal_order_id="WRONG")

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_is_idempotent_when_already_captured(dynamodb_tables):
    """
    Why: a double-click on the PayPal button must not double-charge.
    If `paymentStatus == "completed"`, return 400 with no side effect.
    """
    # Arrange
    seed_order(
        dynamodb_tables.Table("test-orders"),
        paymentStatus="completed",
    )
    from paypal.paypal_capture import handler
    event = _capture_event()

    # Act
    response = handler(event, None)

    # Assert
    assert response["statusCode"] == 400


# =========================================================================
# Happy path + status mapping
# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_completes_order_on_completed(
    dynamodb_tables, mocker
):
    """
    Why: PayPal's `COMPLETED` status must flip the order to
    `paymentStatus=completed` + `orderStatus=paid`. Also persists the
    `paypalCaptureId` for downstream refunds.
    """
    # Arrange
    table = dynamodb_tables.Table("test-orders")
    seed_order(table)
    _patch_paypal_completed(mocker, capture_id="CAP-1")
    mocker.patch(f"{HANDLER_MODULE}.sfn")

    from paypal.paypal_capture import handler

    # Act
    response = handler(_capture_event(), None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert body["paymentStatus"] == "completed"
    assert body["orderStatus"] == "paid"

    updated = table.get_item(
        Key={"userId": "user-1", "orderId": "order-1"}
    ).get("Item")
    assert updated["paymentStatus"] == "completed"
    assert updated["paypalCaptureId"] == "CAP-1"


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_starts_workflow_on_completed(
    dynamodb_tables, mocker
):
    """
    Why: a successful capture MUST start the `OrderWorkflow` Step
    Function (downstream: inventory decrement, confirmation email).
    """
    # Arrange
    seed_order(dynamodb_tables.Table("test-orders"))
    _patch_paypal_completed(mocker)
    mock_sfn = mocker.patch(f"{HANDLER_MODULE}.sfn")

    from paypal.paypal_capture import handler

    # Act
    handler(_capture_event(), None)

    # Assert: workflow triggered exactly once
    assert mock_sfn.start_execution.call_count == 1


@pytest.mark.unit
@pytest.mark.payments
def test_paypal_capture_marks_pending_for_non_completed_status(
    dynamodb_tables, mocker
):
    """
    Why: PayPal can return `PENDING` (review flag). The order must
    NOT be flipped to `paid`; the webhook will reconcile later.
    """
    # Arrange
    seed_order(dynamodb_tables.Table("test-orders"))
    mocker.patch(
        f"{HANDLER_MODULE}._get_paypal_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.post.return_value = fake_paypal_capture_response(
        status="PENDING"
    )
    mock_requests.exceptions.RequestException = Exception
    mocker.patch(f"{HANDLER_MODULE}.sfn")

    from paypal.paypal_capture import handler

    # Act
    response = handler(_capture_event(), None)

    # Assert
    assert response["statusCode"] == 200
    body = decode_body(response)
    assert body["paymentStatus"] == "pending"
