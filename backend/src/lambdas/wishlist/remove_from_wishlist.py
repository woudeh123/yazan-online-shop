"""Customer endpoint: remove a product from the user's wishlist."""

import os

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb
from shared.response import error, success

WISHLIST_TABLE = os.environ["WISHLIST_TABLE"]


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    product_id = (event.get("pathParameters") or {}).get("productId", "").strip()
    if not product_id:
        return error("productId is required")

    table = get_dynamodb().Table(WISHLIST_TABLE)
    table.delete_item(Key={"userId": user_id, "productId": product_id})
    return success({"userId": user_id, "productId": product_id, "removed": True})
