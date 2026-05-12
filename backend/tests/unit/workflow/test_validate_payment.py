"""Unit tests for `workflow.validate_payment` - re-verifies PayPal
capture status before recording the order.

Key behaviors covered:
  * `MOCK-` prefixed `paypalOrderId` short-circuits in non-prod
    (so integration tests don't need a live PayPal call).
  * `MOCK-` IDs do NOT short-circuit in prod - the env-var read at
    import time gates this, so we use `importlib.reload` to refresh
    the cached constant.
  * Non-COMPLETED status raises (routes Step Function to Fail state).
  * Step Functions wraps prior task output under `Payload` - the
    handler must unwrap it.
"""

from __future__ import annotations

import importlib

import pytest

from tests.helpers import fake_paypal_get_order_response


HANDLER_MODULE = "workflow.validate_payment"


# =========================================================================
@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
def test_validate_payment_raises_when_paypal_order_id_missing():
    """Why: missing required field => `ValueError` => Step Function fails."""
    # Arrange
    from workflow.validate_payment import handler

    # Act / Assert
    with pytest.raises(ValueError):
        handler({}, None)


@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
@pytest.mark.slow  # importlib.reload
def test_validate_payment_short_circuits_on_mock_id_in_non_prod(
    monkeypatch,
):
    """
    Why: integration tests use `MOCK-` IDs so they don't hit the
    real PayPal sandbox. The shortcut is gated on `ENVIRONMENT != prod`.
    """
    # Arrange: refresh module so the cached ENVIRONMENT constant updates.
    monkeypatch.setenv("ENVIRONMENT", "dev")
    import workflow.validate_payment as vp
    importlib.reload(vp)

    # Act
    result = vp.handler({"paypalOrderId": "MOCK-abc"}, None)

    # Assert
    assert result["verified"] is True
    assert result["mock"] is True
    assert result["paypalStatus"] == "COMPLETED"


@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
@pytest.mark.slow
def test_validate_payment_does_not_short_circuit_in_prod(
    monkeypatch, mocker
):
    """
    Why: the mock shortcut must be gated to dev/test - otherwise an
    attacker could forge a fake order ID in prod and skip verification.
    """
    # Arrange
    monkeypatch.setenv("ENVIRONMENT", "prod")
    import workflow.validate_payment as vp
    importlib.reload(vp)

    mocker.patch.object(vp, "_get_access_token", return_value="tok")
    mock_requests = mocker.patch.object(vp, "requests")
    mock_requests.get.return_value = fake_paypal_get_order_response(
        "COMPLETED"
    )

    # Act
    result = vp.handler({"paypalOrderId": "MOCK-abc"}, None)

    # Assert: NOT short-circuited (no `mock: True` key in the result).
    assert "mock" not in result


@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
def test_validate_payment_returns_capture_id_on_completed(mocker):
    """
    Why: downstream worker `create_order_record` needs the capture
    ID to persist on the order row (used by future refund flow).
    """
    # Arrange
    mocker.patch(
        f"{HANDLER_MODULE}._get_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.get.return_value = fake_paypal_get_order_response(
        "COMPLETED", "CAP-XYZ"
    )

    from workflow.validate_payment import handler

    # Act
    result = handler({"paypalOrderId": "PP-1"}, None)

    # Assert
    assert result["verified"] is True
    assert result["captureId"] == "CAP-XYZ"


@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
def test_validate_payment_raises_on_unexpected_paypal_status(mocker):
    """
    Why: only COMPLETED/APPROVED proceed. Anything else (`VOIDED`,
    `PAYER_ACTION_REQUIRED`) must fail the workflow - routes to the
    `PaymentFailed` terminal state.
    """
    # Arrange
    mocker.patch(
        f"{HANDLER_MODULE}._get_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.get.return_value = fake_paypal_get_order_response(
        "VOIDED"
    )

    from workflow.validate_payment import handler

    # Act / Assert
    with pytest.raises(Exception, match="not completed"):
        handler({"paypalOrderId": "PP-1"}, None)


@pytest.mark.unit
@pytest.mark.payments
@pytest.mark.workflow
def test_validate_payment_unwraps_step_functions_payload(mocker):
    """
    Why: Step Functions chains task outputs under a `Payload` key.
    The worker must look at both `event["Payload"]` and `event` so
    it works whether invoked first-in-chain or downstream.
    """
    # Arrange
    mocker.patch(
        f"{HANDLER_MODULE}._get_access_token", return_value="tok"
    )
    mock_requests = mocker.patch(f"{HANDLER_MODULE}.requests")
    mock_requests.get.return_value = fake_paypal_get_order_response(
        "COMPLETED"
    )

    from workflow.validate_payment import handler

    # Act
    result = handler({"Payload": {"paypalOrderId": "PP-1"}}, None)

    # Assert
    assert result["paypalOrderId"] == "PP-1"
