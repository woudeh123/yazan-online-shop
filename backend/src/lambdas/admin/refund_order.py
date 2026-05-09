"""Admin endpoint: trigger a PayPal refund for an order, then update local
state and notify the customer.

PayPal Refund API needs the captureId (saved on the order during PayPal
capture). For bank-transfer orders we just mark the order as `refunded` and
leave the actual money movement to manual bank ops.
"""

import json
import os
from datetime import datetime, timezone
from decimal import Decimal

import requests
from boto3.dynamodb.conditions import Key

from shared.audit import log as audit_log
from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_dynamodb, get_orders_table
from shared.mail import esc, send_html
from shared.response import error, parse_body, success

ORDERS_TABLE = os.environ["ORDERS_TABLE"]
PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox")
PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
PAYPAL_BASE = (
    "https://api-m.paypal.com"
    if PAYPAL_MODE == "live"
    else "https://api-m.sandbox.paypal.com"
)


def _paypal_token() -> str:
    resp = requests.post(
        f"{PAYPAL_BASE}/v1/oauth2/token",
        auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _refund_paypal(capture_id: str, amount: Decimal | None = None) -> dict:
    token = _paypal_token()
    body: dict = {}
    if amount is not None:
        body["amount"] = {"value": f"{float(amount):.2f}", "currency_code": "EUR"}
    resp = requests.post(
        f"{PAYPAL_BASE}/v2/payments/captures/{capture_id}/refund",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        json=body,
        timeout=15,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"PayPal refund failed: {resp.status_code} {resp.text}")
    return resp.json()


def _find_order(order_id: str):
    table = get_dynamodb().Table(ORDERS_TABLE)
    result = table.query(
        IndexName="orderId-index",
        KeyConditionExpression=Key("orderId").eq(order_id),
        Limit=1,
    )
    items = result.get("Items", [])
    return items[0] if items else None


def _refund_mail_html(order: dict, amount: Decimal, note: str) -> str:
    return (
        f"<h2>Hallo {esc((order.get('customer') or {}).get('name', 'Kunde'))},</h2>"
        f"<p>wir haben deine Bestellung <strong>#{esc(order.get('orderId', '')[:8])}</strong> "
        f"erstattet. Der Betrag von <strong>€{float(amount):.2f}</strong> wird in den "
        "nächsten 3–5 Werktagen auf dein PayPal- bzw. Bankkonto zurückgebucht.</p>"
        + (f"<p><em>{esc(note)}</em></p>" if note else "")
        + "<p>Bei Fragen melde dich jederzeit per E-Mail oder WhatsApp bei uns.</p>"
    )


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id:
        return error("orderId required")

    body = parse_body(event) or {}
    note = str(body.get("note") or "").strip()[:500]
    requested_amount = body.get("amount")  # optional partial refund

    order = _find_order(order_id)
    if not order:
        return error("Order not found", 404)
    if (order.get("orderStatus") or "").lower() == "refunded":
        return error("Order is already refunded", 400)

    total = Decimal(str(order.get("total", 0) or 0))
    refund_amount = Decimal(str(requested_amount)) if requested_amount else total
    if refund_amount <= 0 or refund_amount > total:
        return error("amount must be > 0 and <= order total", 400)

    payment_method = (order.get("paymentMethod") or "").lower()
    paypal_response = None
    if payment_method == "paypal":
        capture_id = order.get("paypalCaptureId")
        if not capture_id or capture_id == "unknown":
            return error("Cannot refund: PayPal capture ID missing on order", 400)
        try:
            paypal_response = _refund_paypal(capture_id, refund_amount if refund_amount < total else None)
        except Exception as e:
            print(f"PayPal refund failed for {order_id}: {e}")
            return error(f"PayPal refund failed: {e}", 502)

    now = datetime.now(timezone.utc).isoformat()
    history_entry = {
        "status": "refunded",
        "timestamp": now,
        "note": note or f"Refund €{float(refund_amount):.2f} via {payment_method}",
    }
    get_orders_table().update_item(
        Key={"userId": order["userId"], "orderId": order_id},
        UpdateExpression=(
            "SET orderStatus = :s, paymentStatus = :ps, refundedAmount = :amt, "
            "refundedAt = :now, updatedAt = :now, "
            "statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)"
        ),
        ExpressionAttributeValues={
            ":s": "refunded",
            ":ps": "refunded",
            ":amt": refund_amount,
            ":now": now,
            ":entry": [history_entry],
            ":empty": [],
        },
    )

    # Customer notification — best effort
    customer = order.get("customer") or {}
    to_email = customer.get("email") or order.get("userEmail")
    mail_sent = False
    if to_email:
        try:
            send_html(
                to_email,
                f"Erstattung für Bestellung #{order_id[:8]}",
                _refund_mail_html(order, refund_amount, note),
            )
            mail_sent = True
        except Exception as e:
            print(f"refund mail failed for {order_id}: {e}")

    audit_log(
        actor_user_id=get_user_id(event) or "",
        actor_email=get_user_email(event),
        action="order.refund",
        target_type="order",
        target_id=order_id,
        details={
            "amount": float(refund_amount),
            "method": payment_method,
            "note": note,
            "mailSent": str(mail_sent),
        },
    )

    return success(
        {
            "orderId": order_id,
            "refunded": True,
            "amount": float(refund_amount),
            "method": payment_method,
            "mailSent": mail_sent,
            "paypalRefundId": (paypal_response or {}).get("id"),
        }
    )
