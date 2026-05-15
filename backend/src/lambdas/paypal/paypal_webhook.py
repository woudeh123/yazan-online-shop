"""PayPal webhook handler — updates order status on payment events.

Public route (no Cognito JWT). Trust comes from PayPal's webhook signature:
we call `/v1/notifications/verify-webhook-signature` with the headers + body
PayPal sent us, and only act if PayPal confirms it issued the event.

Fail-closed:
  - missing PAYPAL_WEBHOOK_ID in prod → 500 (deploy bug, refuse traffic)
  - missing PAYPAL_WEBHOOK_ID in sandbox → log + reject (was previously a
    silent bypass — see SECURITY_REPORT.md for context)
  - verification API error → 502 (don't pretend it succeeded)
  - verification result != SUCCESS → 403
"""

import json
import os
from datetime import datetime, timezone

import requests

from shared.dynamodb import get_orders_table
from shared.response import error, success

ENVIRONMENT = os.environ.get("ENVIRONMENT", "dev")
PAYPAL_WEBHOOK_ID = os.environ.get("PAYPAL_WEBHOOK_ID", "").strip()


def _get_paypal_base_url():
    mode = os.environ.get("PAYPAL_MODE", "sandbox")
    if mode == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


def _get_paypal_access_token():
    client_id = os.environ["PAYPAL_CLIENT_ID"]
    client_secret = os.environ["PAYPAL_CLIENT_SECRET"]
    base_url = _get_paypal_base_url()

    resp = requests.post(
        f"{base_url}/v1/oauth2/token",
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _ci_header(headers: dict, name: str) -> str:
    """API Gateway lowercases inbound header names, but be defensive."""
    if not headers:
        return ""
    name_lc = name.lower()
    for k, v in headers.items():
        if k.lower() == name_lc:
            return str(v or "")
    return ""


def _verify_webhook(event, access_token) -> bool:
    """Verify webhook signature with PayPal API. Returns True only on
    PayPal's explicit SUCCESS — everything else (network error, unknown
    status, mismatched fields) is False so the caller fails closed."""
    headers = event.get("headers") or {}
    base_url = _get_paypal_base_url()

    if not PAYPAL_WEBHOOK_ID:
        # Deploy misconfig — never trust an unverifiable webhook.
        print("[paypal_webhook] PAYPAL_WEBHOOK_ID not set — refusing")
        return False

    try:
        webhook_event = json.loads(event.get("body") or "{}")
    except (TypeError, json.JSONDecodeError):
        return False

    verification_body = {
        "auth_algo": _ci_header(headers, "paypal-auth-algo"),
        "cert_url": _ci_header(headers, "paypal-cert-url"),
        "transmission_id": _ci_header(headers, "paypal-transmission-id"),
        "transmission_sig": _ci_header(headers, "paypal-transmission-sig"),
        "transmission_time": _ci_header(headers, "paypal-transmission-time"),
        "webhook_id": PAYPAL_WEBHOOK_ID,
        "webhook_event": webhook_event,
    }
    # Bail early if any signing header is missing — PayPal would reject too,
    # but catching it here saves an API round-trip on garbage requests.
    required = (
        "auth_algo",
        "cert_url",
        "transmission_id",
        "transmission_sig",
        "transmission_time",
    )
    if any(not verification_body[k] for k in required):
        print("[paypal_webhook] missing signature headers — rejecting")
        return False

    try:
        resp = requests.post(
            f"{base_url}/v1/notifications/verify-webhook-signature",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            json=verification_body,
            timeout=10,
        )
    except requests.RequestException as e:
        print(f"[paypal_webhook] verify HTTP error: {e}")
        return False

    if resp.status_code != 200:
        print(f"[paypal_webhook] verify non-200: {resp.status_code}")
        return False
    return resp.json().get("verification_status") == "SUCCESS"


def handler(event, context):
    # Body must be present + JSON.
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return error("Invalid JSON", 400)

    # Hard fail on misconfiguration — never log "skipping verification" again.
    if not PAYPAL_WEBHOOK_ID:
        print("[paypal_webhook] PAYPAL_WEBHOOK_ID unset — cannot verify")
        return error("Webhook verification not configured", 500)

    try:
        access_token = _get_paypal_access_token()
    except Exception as e:
        print(f"[paypal_webhook] token fetch failed: {e}")
        return error("Webhook verification failed", 502)

    if not _verify_webhook(event, access_token):
        print("[paypal_webhook] signature verification FAILED")
        return error("Webhook verification failed", 403)

    event_type = body.get("event_type", "")
    handled_events = {
        "PAYMENT.CAPTURE.COMPLETED",
        "PAYMENT.CAPTURE.DENIED",
        "PAYMENT.CAPTURE.REFUNDED",
    }
    if event_type not in handled_events:
        return success({"message": f"Event {event_type} acknowledged"})

    resource = body.get("resource", {}) or {}
    now = datetime.now(timezone.utc).isoformat()
    orders_table = get_orders_table()

    # Find order by PayPal order ID from supplementary_data or custom_id.
    paypal_order_id = None
    try:
        paypal_order_id = (
            resource.get("supplementary_data", {})
            .get("related_ids", {})
            .get("order_id")
        )
    except (AttributeError, KeyError):
        pass

    if not paypal_order_id:
        paypal_order_id = resource.get("custom_id")

    if not paypal_order_id or not isinstance(paypal_order_id, str):
        print(f"[paypal_webhook] no PayPal order id in {event_type}")
        return success({"message": "No order ID found, acknowledged"})
    if len(paypal_order_id) > 64:
        return error("paypalOrderId too long", 400)

    # Look up order by paypalOrderId. Bounded scan + parametrized filter so
    # malformed input can't pivot into expression injection or a full-table walk.
    result = orders_table.scan(
        FilterExpression="paypalOrderId = :ppid",
        ExpressionAttributeValues={":ppid": paypal_order_id},
        Limit=100,
    )
    items = result.get("Items", [])

    if not items:
        # We acknowledge to PayPal so they stop retrying; we log so we
        # notice replays.
        print(f"[paypal_webhook] no order for paypal_id={paypal_order_id}")
        return success({"message": "Order not found, acknowledged"})

    db_order = items[0]

    # Map PayPal events onto our lifecycle vocabulary.
    if event_type == "PAYMENT.CAPTURE.COMPLETED":
        payment_status, order_status = "completed", "paid"
    elif event_type == "PAYMENT.CAPTURE.DENIED":
        payment_status, order_status = "failed", "payment_failed"
    elif event_type == "PAYMENT.CAPTURE.REFUNDED":
        payment_status, order_status = "refunded", "returned"
    else:
        return success({"message": "Acknowledged"})

    orders_table.update_item(
        Key={"userId": db_order["userId"], "orderId": db_order["orderId"]},
        UpdateExpression=(
            "SET paymentStatus = :ps, orderStatus = :os, updatedAt = :now"
        ),
        ExpressionAttributeValues={
            ":ps": payment_status,
            ":os": order_status,
            ":now": now,
        },
    )

    print(
        f"[paypal_webhook] {event_type}: order={db_order['orderId']} "
        f"-> {payment_status}"
    )
    return success({"message": "Webhook processed"})
