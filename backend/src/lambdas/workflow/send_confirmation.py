"""Step Function worker: Send order confirmation email via SES."""

import html
import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

ses = boto3.client("ses")
dynamodb = boto3.resource("dynamodb")
ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "")
FROM_EMAIL = os.environ.get("SES_EMAIL_FROM", "")
FROM_NAME = os.environ.get("SES_FROM_NAME", "OUDEH Shop")
FROM_SOURCE = f"{FROM_NAME} <{FROM_EMAIL}>" if FROM_EMAIL else ""
SELLER_EMAIL = os.environ.get("SELLER_EMAIL", "") or FROM_EMAIL


def _claim_send(user_id: str, order_id: str) -> bool:
    """Atomically mark the order as confirmation-sent. Returns False if another
    invocation already claimed it (i.e. we should skip sending)."""
    if not ORDERS_TABLE or not user_id or not order_id:
        return True
    try:
        dynamodb.Table(ORDERS_TABLE).update_item(
            Key={"userId": user_id, "orderId": order_id},
            UpdateExpression="SET confirmationSent = :true, confirmationSentAt = :now",
            ConditionExpression="attribute_not_exists(confirmationSent) OR confirmationSent = :false",
            ExpressionAttributeValues={
                ":true": True,
                ":false": False,
                ":now": datetime.now(timezone.utc).isoformat(),
            },
        )
        return True
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def _items_html(items: list) -> str:
    if not items:
        return "<p><em>No items.</em></p>"
    rows = "".join(
        f"<tr>"
        f"<td style='padding:4px 8px;border:1px solid #ddd'>{_esc(i.get('name'))}</td>"
        f"<td style='padding:4px 8px;border:1px solid #ddd;text-align:center'>{_esc(i.get('quantity'))}</td>"
        f"<td style='padding:4px 8px;border:1px solid #ddd;text-align:right'>€{_esc(i.get('price'))}</td>"
        f"</tr>"
        for i in items
    )
    return (
        "<table style='border-collapse:collapse;margin-top:8px'>"
        "<thead><tr>"
        "<th style='padding:4px 8px;border:1px solid #ddd;text-align:left'>Produkt</th>"
        "<th style='padding:4px 8px;border:1px solid #ddd'>Menge</th>"
        "<th style='padding:4px 8px;border:1px solid #ddd'>Preis</th>"
        "</tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def _send_customer_email(to_email: str, order_id: str, total) -> None:
    ses.send_email(
        Source=FROM_SOURCE,
        Destination={"ToAddresses": [to_email]},
        Message={
            "Subject": {"Data": f"Order Confirmation - {order_id}"},
            "Body": {
                "Html": {
                    "Data": (
                        f"<h2>Thank you for your order!</h2>"
                        f"<p>Order ID: <strong>{_esc(order_id)}</strong></p>"
                        f"<p>Total: <strong>€{_esc(total)}</strong></p>"
                        f"<p>We will process your order shortly.</p>"
                    )
                }
            },
        },
    )


def _send_seller_email(payload: dict) -> None:
    if not SELLER_EMAIL:
        return
    customer = payload.get("customer", {})
    order_id = payload.get("orderId", "N/A")
    total = payload.get("total", 0)
    payment_method = payload.get("paymentMethod", "")
    paypal_capture_id = payload.get("paypalCaptureId", "")
    items = payload.get("items", [])

    body = (
        f"<h2>Neue Bestellung — {_esc(order_id)}</h2>"
        f"<p><strong>Gesamt:</strong> €{_esc(total)}<br>"
        f"<strong>Zahlung:</strong> {_esc(payment_method)}"
        + (f" (Capture {_esc(paypal_capture_id)})" if paypal_capture_id else "")
        + "</p>"
        f"<h3>Kunde</h3>"
        f"<p>"
        f"{_esc(customer.get('name'))}<br>"
        f"{_esc(customer.get('email'))}<br>"
        f"{_esc(customer.get('street'))}<br>"
        f"{_esc(customer.get('zip'))} {_esc(customer.get('city'))}"
        f"</p>"
        f"<h3>Artikel</h3>"
        f"{_items_html(items)}"
    )

    ses.send_email(
        Source=FROM_SOURCE,
        Destination={"ToAddresses": [SELLER_EMAIL]},
        Message={
            "Subject": {"Data": f"[OUDEH] Neue Bestellung {order_id} — €{total}"},
            "Body": {"Html": {"Data": body}},
        },
    )


def handler(event, context):
    """Send confirmation to customer AND seller. Failures are non-fatal."""
    payload = event.get("Payload", event)
    customer = payload.get("customer", {})
    to_email = customer.get("email")
    user_id = payload.get("userId", "")
    order_id = payload.get("orderId", "N/A")
    total = payload.get("total", 0)

    if not FROM_EMAIL:
        return {"emailSent": False, "reason": "SES_EMAIL_FROM not configured"}

    if not _claim_send(user_id, order_id):
        print(f"Confirmation for {order_id} already sent — skipping duplicate")
        return {"emailSent": False, "skipped": True, "reason": "already sent"}

    customer_sent = False
    seller_sent = False

    if to_email:
        try:
            _send_customer_email(to_email, order_id, total)
            customer_sent = True
        except Exception as e:
            print(f"Customer email failed for {order_id}: {e}")

    try:
        _send_seller_email(payload)
        seller_sent = bool(SELLER_EMAIL)
    except Exception as e:
        print(f"Seller email failed for {order_id}: {e}")

    return {
        "emailSent": customer_sent or seller_sent,
        "customerSent": customer_sent,
        "sellerSent": seller_sent,
    }
