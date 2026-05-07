"""Customer endpoint: attach or update a free-form note on their own order.

Distinct from feedback (which is rating + comment, only post-delivery). A note
can be left on any order at any time and is visible to the admin in the orders
panel — useful for "Bitte an Packstation liefern", questions, or follow-ups.
"""

from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key

from shared.auth import get_user_id
from shared.dynamodb import get_orders_table
from shared.response import error, parse_body, success

MAX_NOTE_LEN = 1000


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

    now = datetime.now(timezone.utc).isoformat()
    table.update_item(
        Key={"userId": user_id, "orderId": order_id},
        UpdateExpression="SET customerNote = :n, customerNoteUpdatedAt = :u",
        ExpressionAttributeValues={":n": note, ":u": now},
    )
    return success({"orderId": order_id, "note": note, "updatedAt": now})
