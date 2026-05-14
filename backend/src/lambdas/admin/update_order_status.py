"""Admin endpoint: update order status + tracking, optionally mail the customer.

Status flow: pending -> paid -> shipped -> delivered (with optional `returned`).
Triggers SES mail on shipped/delivered/returned. Writes a statusHistory entry
on every transition so the admin UI can show the timeline.
"""

import json
import os
import traceback
from datetime import datetime, timezone
from decimal import Decimal

from boto3.dynamodb.conditions import Key

from shared.audit import log as audit_log
from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_dynamodb, get_orders_table
from shared.mail import (
    delivered_email_html,
    returned_email_html,
    shipped_email_html,
    send_html,
    send_html_with_pdf,
)
from shared.response import error, parse_body, success

# NOTE: `shared.invoice` pulls in `reportlab` (a heavy native dep that lives in
# the Lambda Layer). It is imported LAZILY inside the `shipped` branch only —
# importing it at module level meant a missing/stale layer broke EVERY status
# update (paid, delivered, …) with an init-time ImportError, not just the one
# path that actually needs a PDF.

ALLOWED_STATUSES = {"pending", "paid", "shipped", "delivered", "returned", "cancelled"}
MAX_NOTE_LEN = 500
MAX_TRACKING_LEN = 80
MAX_CARRIER_LEN = 40

ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _find_order_by_id(order_id: str):
    """Resolve an order by orderId via the GSI (admin doesn't know userId)."""
    table = get_dynamodb().Table(ORDERS_TABLE)
    result = table.query(
        IndexName="orderId-index",
        KeyConditionExpression=Key("orderId").eq(order_id),
        Limit=1,
    )
    items = result.get("Items", [])
    return items[0] if items else None


def _send_status_mail(order: dict, status: str, tracking: str, carrier: str, note: str):
    customer = order.get("customer", {}) or {}
    to_email = customer.get("email") or order.get("userEmail")
    if not to_email:
        return False, "no recipient email"
    name = customer.get("name", "")
    order_id = order.get("orderId", "")
    try:
        if status == "shipped":
            html_body = shipped_email_html(name, order_id, tracking, carrier, note)
            subject = f"Deine Bestellung #{order_id[:8]} ist unterwegs"
            # Attach the German VAT invoice PDF on the shipping mail — this is
            # the canonical "delivery moment" so the customer keeps the
            # invoice together with the tracking info. PDF generation failure
            # falls back to a regular HTML mail so the customer still hears.
            # Lazy import: keeps the heavy `reportlab` dependency off the
            # module-load path so the other status transitions never break
            # if the layer is missing it.
            try:
                from shared.invoice import build_invoice_pdf, invoice_number

                pdf = build_invoice_pdf(order)
                send_html_with_pdf(
                    to_email, subject, html_body,
                    pdf, f"rechnung-{invoice_number(order_id, order.get('createdAt'))}.pdf",
                )
                return True, None
            except Exception as pdf_err:
                print(f"PDF invoice generation failed for {order_id}: {pdf_err}")
                # Fall through to plain HTML send so the shipping notification
                # still goes out even if PDF generation breaks.
                send_html(to_email, subject, html_body)
                return True, f"sent without invoice ({pdf_err})"
        elif status == "delivered":
            html_body = delivered_email_html(name, order_id, note)
            subject = f"Deine Bestellung #{order_id[:8]} wurde zugestellt"
        elif status == "returned":
            html_body = returned_email_html(name, order_id, note)
            subject = f"Deine Rücksendung #{order_id[:8]} ist eingegangen"
        else:
            return False, "no mail for this status"
        send_html(to_email, subject, html_body)
        return True, None
    except Exception as e:
        print(f"Mail send failed for order {order_id} ({status}): {e}")
        return False, str(e)


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id:
        return error("orderId is required")

    body = parse_body(event) or {}

    status = str(body.get("status", "")).strip().lower()
    if status not in ALLOWED_STATUSES:
        return error(
            f"status must be one of: {', '.join(sorted(ALLOWED_STATUSES))}", 400
        )

    tracking_number = str(body.get("trackingNumber") or "").strip()[:MAX_TRACKING_LEN]
    carrier = str(body.get("carrier") or "").strip()[:MAX_CARRIER_LEN]
    note = str(body.get("note") or "").strip()[:MAX_NOTE_LEN]

    if status == "shipped" and not tracking_number:
        return error("trackingNumber is required when status = shipped", 400)

    # ── Persist the status change ───────────────────────────────────────────
    # Everything from the lookup through the DynamoDB write is wrapped so an
    # unexpected failure surfaces a real message (and a CloudWatch traceback)
    # instead of a bare, undebuggable 500.
    try:
        order = _find_order_by_id(order_id)
        if not order:
            return error("Order not found", 404)

        now = datetime.now(timezone.utc).isoformat()
        history_entry = {
            "status": status,
            "timestamp": now,
            "note": note,
        }
        if tracking_number:
            history_entry["trackingNumber"] = tracking_number
        if carrier:
            history_entry["carrier"] = carrier

        update_parts = [
            "orderStatus = :status",
            "updatedAt = :now",
            "statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)",
        ]
        expr_values = {
            ":status": status,
            ":now": now,
            ":entry": [history_entry],
            ":empty": [],
        }
        if tracking_number:
            update_parts.append("trackingNumber = :tn")
            expr_values[":tn"] = tracking_number
        if carrier:
            update_parts.append("carrier = :ca")
            expr_values[":ca"] = carrier

        orders_table = get_orders_table()
        orders_table.update_item(
            Key={"userId": order["userId"], "orderId": order_id},
            UpdateExpression="SET " + ", ".join(update_parts),
            ExpressionAttributeValues=expr_values,
        )
    except Exception as e:
        traceback.print_exc()
        return error(f"Failed to update order status: {e}", 500)

    # Audit + mail are best-effort: the status change above already
    # succeeded, so a failure here must not turn the whole call into a 500.
    try:
        audit_log(
            actor_user_id=get_user_id(event) or "",
            actor_email=get_user_email(event),
            action="order.status_change",
            target_type="order",
            target_id=order_id,
            details={
                "status": status,
                "trackingNumber": tracking_number,
                "carrier": carrier,
                "note": note,
            },
        )
    except Exception as e:  # audit_log already swallows, but belt-and-braces
        print(f"audit_log raised unexpectedly: {e}")

    mail_sent = False
    mail_error = None
    if status in {"shipped", "delivered", "returned"}:
        try:
            mail_sent, mail_error = _send_status_mail(
                order, status, tracking_number, carrier, note
            )
        except Exception as e:
            traceback.print_exc()
            mail_error = str(e)

    return success(
        {
            "orderId": order_id,
            "status": status,
            "trackingNumber": tracking_number or None,
            "carrier": carrier or None,
            "mailSent": mail_sent,
            "mailError": mail_error,
            "updatedAt": now,
        }
    )
