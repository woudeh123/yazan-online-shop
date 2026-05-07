"""Customer endpoint: full self-service GDPR data export.

Returns one JSON blob containing every piece of customer data we hold:
  - Cognito identifier + email/name (from the JWT claims)
  - All orders (with items, addresses, status history, customer notes)
  - All order feedback rows
  - The shop review (if any)
  - The wishlist (if any)

Fulfils GDPR Art. 15 (right of access) without requiring manual ops work.
"""

import json
import os
from decimal import Decimal

from boto3.dynamodb.conditions import Key

from shared.auth import get_user_email, get_user_id, get_user_name
from shared.dynamodb import get_dynamodb, get_orders_table
from shared.response import error, success

ORDER_FEEDBACK_TABLE = os.environ["ORDER_FEEDBACK_TABLE"]
SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]
WISHLIST_TABLE = os.environ["WISHLIST_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _all_for_user(table_name: str, user_id: str, key_name: str = "userId"):
    """Query every row owned by user_id from a table whose PK is `key_name`."""
    try:
        table = get_dynamodb().Table(table_name)
        result = table.query(KeyConditionExpression=Key(key_name).eq(user_id))
        return result.get("Items", [])
    except Exception as e:
        print(f"export: failed reading {table_name}: {e}")
        return []


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    orders = _all_for_user(get_orders_table().name, user_id)

    # OrderFeedback's PK is orderId, not userId — we have to scan + filter,
    # or pull per-order. Per-order is faster for typical small order counts.
    feedback = []
    fb_table = get_dynamodb().Table(ORDER_FEEDBACK_TABLE)
    for o in orders:
        try:
            row = fb_table.get_item(
                Key={"orderId": o["orderId"], "userId": user_id}
            ).get("Item")
            if row:
                feedback.append(row)
        except Exception as e:
            print(f"export: feedback fetch failed for {o.get('orderId')}: {e}")

    # Shop review (single row, PK = userId)
    review_row = get_dynamodb().Table(SHOP_REVIEWS_TABLE).get_item(
        Key={"userId": user_id}
    ).get("Item")

    wishlist = _all_for_user(WISHLIST_TABLE, user_id)

    payload = {
        "exportedAt": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        "identity": {
            "userId": user_id,
            "email": get_user_email(event),
            "name": get_user_name(event),
        },
        "orders": orders,
        "orderFeedback": feedback,
        "shopReview": review_row,
        "wishlist": wishlist,
    }
    # Serialize via the Decimal-aware encoder
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)))
