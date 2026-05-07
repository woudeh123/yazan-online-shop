"""Customer endpoint: add a product to the user's wishlist (idempotent —
calling twice with the same productId is a no-op)."""

import os
from datetime import datetime, timezone

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb
from shared.response import error, parse_body, success

WISHLIST_TABLE = os.environ["WISHLIST_TABLE"]


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    body = parse_body(event) or {}
    product_id = str(body.get("productId") or "").strip()
    if not product_id or len(product_id) > 64:
        return error("Valid productId required")

    table = get_dynamodb().Table(WISHLIST_TABLE)
    table.put_item(
        Item={
            "userId": user_id,
            "productId": product_id,
            "addedAt": datetime.now(timezone.utc).isoformat(),
        }
    )
    return success({"userId": user_id, "productId": product_id}, 201)
