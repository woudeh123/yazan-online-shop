"""PayPal webhook handler — updates order status on payment events."""

import json
import os
from datetime import datetime, timezone

import requests
from boto3.dynamodb.conditions import Key

from shared.dynamodb import get_orders_table
from shared.response import error, success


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


def _verify_webhook(event, access_token):
    """Verify webhook signature with PayPal API."""
    headers = event.get("headers", {})
    base_url = _get_paypal_base_url()
    webhook_id = os.environ.get("PAYPAL_WEBHOOK_ID", "")

    if not webhook_id:
        print("WARNING: PAYPAL_WEBHOOK_ID not set, skipping verification")
        return True

    verification_body = {
        "auth_algo": headers.get("paypal-auth-algo", ""),
        "cert_url": headers.get("paypal-cert-url", ""),
        "transmission_id": headers.get("paypal-transmission-id", ""),
        "transmission_sig": headers.get("paypal-transmission-sig", ""),
        "transmission_time": headers.get("paypal-transmission-time", ""),
        "webhook_id": webhook_id,
        "webhook_event": json.loads(event.get("body", "{}")),
    }

    resp = requests.post(
        f"{base_url}/v1/notifications/verify-webhook-signature",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
        },
        json=verification_body,
        timeout=10,
    )

    if resp.status_code == 200:
        return resp.json().get("verification_status") == "SUCCESS"
    return False


def handler(event, context):
    try:
        body = json.loads(event.get("body", "{}"))
    except json.JSONDecodeError:
        return error("Invalid JSON", 400)

    event_type = body.get("event_type", "")

    # Verify webhook (best effort — log but don't block in sandbox)
    try:
        access_token = _get_paypal_access_token()
        is_valid = _verify_webhook(event, access_token)
        if not is_valid:
            mode = os.environ.get("PAYPAL_MODE", "sandbox")
            if mode == "live":
                print("Webhook verification FAILED in production")
                return error("Webhook verification failed", 403)
            else:
                print("Webhook verification failed in sandbox — proceeding anyway")
    except Exception as e:
        print(f"Webhook verification error: {e}")

    # Handle relevant events
    handled_events = [
        "PAYMENT.CAPTURE.COMPLETED",
        "PAYMENT.CAPTURE.DENIED",
        "PAYMENT.CAPTURE.REFUNDED",
    ]

    if event_type not in handled_events:
        return success({"message": f"Event {event_type} acknowledged"})

    resource = body.get("resource", {})
    now = datetime.now(timezone.utc).isoformat()
    orders_table = get_orders_table()

    # Find order by PayPal order ID from supplementary_data or custom_id
    paypal_order_id = None
    try:
        paypal_order_id = resource.get("supplementary_data", {}).get(
            "related_ids", {}
        ).get("order_id")
    except (AttributeError, KeyError):
        pass

    if not paypal_order_id:
        paypal_order_id = resource.get("custom_id")

    if not paypal_order_id:
        print(f"Cannot find PayPal order ID in webhook event: {event_type}")
        return success({"message": "No order ID found, acknowledged"})

    # Look up order by paypalOrderId. We don't have a GSI on paypalOrderId, but
    # we keep the scan parametrized (no string concatenation into the
    # FilterExpression) so user-controlled values can never become DynamoDB
    # syntax. Limit so a malicious webhook can't force us to scan the whole table.
    result = orders_table.scan(
        FilterExpression="paypalOrderId = :ppid",
        ExpressionAttributeValues={":ppid": paypal_order_id},
        Limit=100,
    )
    items = result.get("Items", [])

    if not items:
        print(f"No order found for PayPal order {paypal_order_id}")
        return success({"message": "Order not found, acknowledged"})

    db_order = items[0]

    # Update based on event type — aligned with the new lifecycle vocabulary
    # (pending → paid → shipped → delivered → returned).
    if event_type == "PAYMENT.CAPTURE.COMPLETED":
        payment_status = "completed"
        order_status = "paid"
    elif event_type == "PAYMENT.CAPTURE.DENIED":
        payment_status = "failed"
        order_status = "payment_failed"
    elif event_type == "PAYMENT.CAPTURE.REFUNDED":
        payment_status = "refunded"
        order_status = "returned"
    else:
        return success({"message": "Acknowledged"})

    orders_table.update_item(
        Key={"userId": db_order["userId"], "orderId": db_order["orderId"]},
        UpdateExpression="SET paymentStatus = :ps, orderStatus = :os, updatedAt = :now",
        ExpressionAttributeValues={
            ":ps": payment_status,
            ":os": order_status,
            ":now": now,
        },
    )

    print(f"Webhook {event_type}: order {db_order['orderId']} → {payment_status}")
    return success({"message": "Webhook processed"})
