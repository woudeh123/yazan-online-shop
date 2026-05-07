"""Customer endpoint: fetch their own feedback for one order (so the UI knows
whether the customer has already rated this order)."""

import json
import os
from decimal import Decimal

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb
from shared.response import error, success

ORDER_FEEDBACK_TABLE = os.environ.get("ORDER_FEEDBACK_TABLE", "")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id:
        return error("orderId is required")

    table = get_dynamodb().Table(ORDER_FEEDBACK_TABLE)
    result = table.get_item(Key={"orderId": order_id, "userId": user_id})
    item = result.get("Item")

    if not item:
        return success({"orderId": order_id, "feedback": None})

    feedback = json.loads(json.dumps(item, cls=_DecimalEncoder))
    return success({"orderId": order_id, "feedback": feedback})
