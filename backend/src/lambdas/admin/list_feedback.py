"""Admin endpoint: list all feedback entries for one order."""

import json
import os
from decimal import Decimal

from boto3.dynamodb.conditions import Key

from shared.auth import is_admin
from shared.dynamodb import get_dynamodb
from shared.response import error, success

ORDER_FEEDBACK_TABLE = os.environ.get("ORDER_FEEDBACK_TABLE", "")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    order_id = (event.get("pathParameters") or {}).get("orderId", "").strip()
    if not order_id:
        return error("orderId is required")

    table = get_dynamodb().Table(ORDER_FEEDBACK_TABLE)
    result = table.query(
        KeyConditionExpression=Key("orderId").eq(order_id),
    )
    items = json.loads(json.dumps(result.get("Items", []), cls=_DecimalEncoder))
    return success({"orderId": order_id, "feedback": items})
