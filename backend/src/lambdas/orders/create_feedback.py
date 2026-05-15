"""Customer endpoint: submit feedback (1-5 stars + optional comment) for an order.

Auth: customer must be logged in AND must own the order (userId from JWT must
match the order's userId). The feedback row is keyed (orderId, userId) so the
same user can only leave one entry per order.
"""

import os
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb, get_orders_table
from shared.mail import feedback_admin_email_html, send_html
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import sanitize_text

MAX_COMMENT_LEN = 2000
ORDER_FEEDBACK_TABLE = os.environ.get("ORDER_FEEDBACK_TABLE", "")
SELLER_EMAIL = os.environ.get("SELLER_EMAIL") or os.environ.get("SES_EMAIL_FROM", "")


def _user_owns_order(user_id: str, order_id: str) -> dict | None:
    """Look up the order by orderId via GSI and verify it belongs to this user."""
    table = get_orders_table()
    result = table.query(
        IndexName="orderId-index",
        KeyConditionExpression=Key("orderId").eq(order_id),
        Limit=1,
    )
    items = result.get("Items", [])
    if not items:
        return None
    order = items[0]
    if order.get("userId") != user_id:
        return None
    return order


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    # Per-user rate-limit. Feedback emails the seller — without this an
    # attacker can spam the inbox by hammering this endpoint.
    rl = enforce_default(event, bucket="feedback_submit", extra=user_id)
    if rl is not None:
        return rl

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id or len(order_id) > 64:
        return error("orderId is required")

    body = parse_body(event) or {}

    try:
        rating = int(body.get("rating"))
    except (TypeError, ValueError):
        return error("rating must be an integer 1-5", 400)
    if rating < 1 or rating > 5:
        return error("rating must be between 1 and 5", 400)

    comment = sanitize_text(body.get("comment"), max_len=MAX_COMMENT_LEN)
    if len(comment) > MAX_COMMENT_LEN:
        return error(f"comment may not exceed {MAX_COMMENT_LEN} characters", 400)

    order = _user_owns_order(user_id, order_id)
    if not order:
        return error("Order not found", 404)

    now = datetime.now(timezone.utc).isoformat()
    item = {
        "orderId": order_id,
        "userId": user_id,
        "rating": rating,
        "comment": comment,
        "createdAt": now,
        "customerName": (order.get("customer") or {}).get("name", ""),
        "customerEmail": (order.get("customer") or {}).get("email", ""),
    }

    feedback_table = get_dynamodb().Table(ORDER_FEEDBACK_TABLE)
    feedback_table.put_item(Item=item)

    if SELLER_EMAIL:
        try:
            send_html(
                SELLER_EMAIL,
                f"[OUDEH] Neues Feedback zu #{order_id[:8]}",
                feedback_admin_email_html(
                    order_id, item["customerName"], rating, comment
                ),
            )
        except Exception as e:
            print(f"Admin feedback notification failed for order {order_id}: {e}")

    return success(
        {"orderId": order_id, "rating": rating, "createdAt": now},
        201,
    )
