"""Step Function worker: Validate PayPal payment was captured."""

import os
import requests


PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox")
PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "dev")

PAYPAL_BASE = (
    "https://api-m.paypal.com"
    if PAYPAL_MODE == "live"
    else "https://api-m.sandbox.paypal.com"
)


def _get_access_token():
    resp = requests.post(
        f"{PAYPAL_BASE}/v1/oauth2/token",
        auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def handler(event, context):
    """Verify the PayPal order was completed/captured."""
    payload = event.get("Payload", event)
    paypal_order_id = payload.get("paypalOrderId")

    if not paypal_order_id:
        raise ValueError("paypalOrderId is required")

    # Mock payments — only accepted on non-prod stacks, never call PayPal
    if paypal_order_id.startswith("MOCK-") and ENVIRONMENT != "prod":
        return {
            "paypalOrderId": paypal_order_id,
            "paypalStatus": "COMPLETED",
            "captureId": f"MOCK-CAPTURE-{paypal_order_id}",
            "verified": True,
            "mock": True,
        }

    token = _get_access_token()
    resp = requests.get(
        f"{PAYPAL_BASE}/v2/checkout/orders/{paypal_order_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    resp.raise_for_status()
    order_data = resp.json()

    status = order_data.get("status")
    if status not in ("COMPLETED", "APPROVED"):
        raise Exception(f"PayPal order not completed, status: {status}")

    capture_id = None
    purchases = order_data.get("purchase_units", [])
    if purchases:
        captures = purchases[0].get("payments", {}).get("captures", [])
        if captures:
            capture_id = captures[0].get("id")

    return {
        "paypalOrderId": paypal_order_id,
        "paypalStatus": status,
        "captureId": capture_id,
        "verified": True,
    }
