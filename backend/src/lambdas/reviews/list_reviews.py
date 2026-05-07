"""Public endpoint: list all shop reviews, newest first.

Auth: NONE — anyone visiting the shop should see what other customers say.
We do NOT expose userId in the response (only the display userName) to avoid
leaking information that could be used to enumerate Cognito subs.
"""

import json
import os
from decimal import Decimal

from shared.dynamodb import get_dynamodb
from shared.response import error, success

SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    table = get_dynamodb().Table(SHOP_REVIEWS_TABLE)
    try:
        result = table.scan()
        items = result.get("Items", [])
        # Sort newest first using whichever timestamp is present.
        items.sort(key=lambda i: i.get("updatedAt") or i.get("createdAt") or "",
                   reverse=True)
        # Strip userId before returning to the public — clients only need
        # name + rating + comment + timestamp to render.
        cleaned = [
            {
                "userName": it.get("userName", "Kunde"),
                "rating": it.get("rating"),
                "comment": it.get("comment", ""),
                "createdAt": it.get("createdAt"),
                "updatedAt": it.get("updatedAt"),
            }
            for it in items
        ]
        return success(json.loads(json.dumps(cleaned, cls=_DecimalEncoder)))
    except Exception as e:
        print(f"Failed to list shop reviews: {e}")
        return error("Failed to load reviews", 500)
