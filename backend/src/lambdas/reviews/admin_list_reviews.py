"""Admin endpoint: list all shop reviews including userId so the moderation UI
has a stable key for the delete action. Public list_reviews strips userId."""

import json
import os
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_dynamodb
from shared.response import error, success

SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    table = get_dynamodb().Table(SHOP_REVIEWS_TABLE)
    result = table.scan()
    items = result.get("Items", [])
    items.sort(key=lambda i: i.get("updatedAt") or i.get("createdAt") or "",
               reverse=True)
    return success(json.loads(json.dumps(items, cls=_DecimalEncoder)))
