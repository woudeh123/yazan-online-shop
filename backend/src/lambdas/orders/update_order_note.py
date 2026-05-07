"""Customer endpoint: attach or update a free-form note on their own order.

Distinct from feedback (which is rating + comment, only post-delivery). A note
can be left on any order at any time and is visible to the admin in the orders
panel — useful for "Bitte an Packstation liefern", questions, or follow-ups.

Side effect: notifies the admin (SELLER_EMAIL) by mail with the note text and
a deep-link to the order in the admin panel, so the admin doesn't have to keep
poll-checking the orders page.
"""

import os
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key

from shared.auth import get_user_id
from shared.dynamodb import get_orders_table
from shared.mail import note_admin_email_html, send_html
from shared.response import error, parse_body, success

MAX_NOTE_LEN = 1000
SELLER_EMAIL = os.environ.get("SELLER_EMAIL") or os.environ.get("SES_EMAIL_FROM", "")


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id:
        return error("orderId is required")

    body = parse_body(event) or {}
    note = str(body.get("note") or "").strip()
    if len(note) > MAX_NOTE_LEN:
        return error(f"note may not exceed {MAX_NOTE_LEN} characters", 400)

    table = get_orders_table()
    # Look up via GSI to verify ownership without forcing the client to know the
    # composite key (orderId + userId).
    result = table.query(
        IndexName="orderId-index",
        KeyConditionExpression=Key("orderId").eq(order_id),
        Limit=1,
    )
    items = result.get("Items", [])
    if not items:
        return error("Order not found", 404)
    order = items[0]
    if order.get("userId") != user_id:
        return error("Order not found", 404)

    # Skip the admin notification when the note didn't actually change — avoids
    # spamming us if the customer hits "Speichern" twice in a row.
    previous_note = (order.get("customerNote") or "").strip()
    note_changed = note != previous_note

    now = datetime.now(timezone.utc).isoformat()
    table.update_item(
        Key={"userId": user_id, "orderId": order_id},
        UpdateExpression="SET customerNote = :n, customerNoteUpdatedAt = :u",
        ExpressionAttributeValues={":n": note, ":u": now},
    )

    # Mail the admin. Failures here must NOT fail the customer's API call —
    # the note is already persisted; mail is best-effort.
    if note_changed and SELLER_EMAIL:
        customer = order.get("customer") or {}
        try:
            send_html(
                SELLER_EMAIL,
                f"[OUDEH] Neue Kunden-Notiz zu #{order_id[:8]}",
                note_admin_email_html(
                    order_id,
                    customer.get("name", ""),
                    customer.get("email", ""),
                    note,
                ),
            )
        except Exception as e:
            print(f"Admin note notification failed for order {order_id}: {e}")

    return success({"orderId": order_id, "note": note, "updatedAt": now})
