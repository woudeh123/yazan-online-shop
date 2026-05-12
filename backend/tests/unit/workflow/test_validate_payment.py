"""Unit tests for workflow.validate_payment — PayPal status check + mock shortcut."""

from unittest.mock import MagicMock, patch

import pytest


def _fake_get_response(status="COMPLETED", capture_id="CAP-1"):
    resp = MagicMock()
    resp.json.return_value = {
        "status": status,
        "purchase_units": [{"payments": {"captures": [{"id": capture_id}]}}],
    }
    resp.raise_for_status.return_value = None
    return resp


def test_missing_paypal_order_id_raises():
    from workflow.validate_payment import handler
    with pytest.raises(ValueError):
        handler({}, None)


def test_mock_order_short_circuits_in_non_prod(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "dev")
    # Reload module so the cached ENVIRONMENT constant is refreshed.
    import importlib
    import workflow.validate_payment as vp
    importlib.reload(vp)
    result = vp.handler({"paypalOrderId": "MOCK-abc"}, None)
    assert result["verified"] is True
    assert result["mock"] is True
    assert result["paypalStatus"] == "COMPLETED"


def test_mock_order_not_allowed_in_prod(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    import importlib
    import workflow.validate_payment as vp
    importlib.reload(vp)
    # In prod, MOCK- IDs would fall through to PayPal — patch that call.
    with patch.object(vp, "requests") as mock_requests, \
         patch.object(vp, "_get_access_token", return_value="tok"):
        mock_requests.get.return_value = _fake_get_response("COMPLETED")
        result = vp.handler({"paypalOrderId": "MOCK-abc"}, None)
    assert "mock" not in result


def test_completed_status_returns_capture_id():
    from workflow.validate_payment import handler
    with patch("workflow.validate_payment.requests") as mock_requests, \
         patch("workflow.validate_payment._get_access_token", return_value="tok"):
        mock_requests.get.return_value = _fake_get_response("COMPLETED", "CAP-XYZ")
        result = handler({"paypalOrderId": "PP-1"}, None)
    assert result["verified"] is True
    assert result["captureId"] == "CAP-XYZ"


def test_unknown_status_raises():
    from workflow.validate_payment import handler
    with patch("workflow.validate_payment.requests") as mock_requests, \
         patch("workflow.validate_payment._get_access_token", return_value="tok"):
        mock_requests.get.return_value = _fake_get_response("VOIDED")
        with pytest.raises(Exception, match="not completed"):
            handler({"paypalOrderId": "PP-1"}, None)


def test_payload_wrapper_unwrapped():
    """The Step Function passes the previous task's result under 'Payload'."""
    from workflow.validate_payment import handler
    with patch("workflow.validate_payment.requests") as mock_requests, \
         patch("workflow.validate_payment._get_access_token", return_value="tok"):
        mock_requests.get.return_value = _fake_get_response("COMPLETED")
        result = handler({"Payload": {"paypalOrderId": "PP-1"}}, None)
    assert result["paypalOrderId"] == "PP-1"
