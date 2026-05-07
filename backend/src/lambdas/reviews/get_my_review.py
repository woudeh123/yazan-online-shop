"""Customer endpoint: fetch the current user's own review (or null) so the
edit form can prefill with what they wrote previously."""

import json
import os
from decimal import Decimal

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb
from shared.response import error, success

SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    table = get_dynamodb().Table(SHOP_REVIEWS_TABLE)
    item = table.get_item(Key={"userId": user_id}).get("Item")
    if not item:
        return success({"review": None})
    return success({"review": json.loads(json.dumps(item, cls=_DecimalEncoder))})
