"""Customer endpoint: list the user's wishlisted products with full product
data joined in (so the frontend can render cards without a second roundtrip)."""

import json
import os
from decimal import Decimal

from boto3.dynamodb.conditions import Key

from shared.auth import get_user_id
from shared.dynamodb import get_dynamodb, get_products_table
from shared.response import error, success

WISHLIST_TABLE = os.environ["WISHLIST_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    wishlist_table = get_dynamodb().Table(WISHLIST_TABLE)
    products_table = get_products_table()

    entries = wishlist_table.query(
        KeyConditionExpression=Key("userId").eq(user_id),
    ).get("Items", [])

    # Hydrate with product data; quietly drop wishlist entries whose product
    # has since been deleted (admin removed it from the catalogue).
    hydrated = []
    for entry in entries:
        result = products_table.get_item(Key={"id": entry["productId"]})
        product = result.get("Item")
        if not product:
            continue
        # Normalise old `image` field to `images` for consistency with /products
        if "images" not in product:
            old = product.pop("image", None)
            product["images"] = [old] if old else []
        hydrated.append({
            "addedAt": entry.get("addedAt"),
            "product": product,
        })

    # Newest first
    hydrated.sort(key=lambda x: x.get("addedAt") or "", reverse=True)
    return success(json.loads(json.dumps(hydrated, cls=_DecimalEncoder)))
