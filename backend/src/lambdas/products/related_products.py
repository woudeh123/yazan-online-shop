"""Public endpoint: return up to 4 related products for a given product id.

Strategy: same category, exclude the source product itself, prefer items in
stock. Falls back to "any other product" if the category is empty or the
source product has no category.
"""

import json
import os
from decimal import Decimal

from shared.dynamodb import get_products_table
from shared.response import error, success

MAX_RELATED = 4


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _normalize(p: dict) -> dict:
    if "images" not in p:
        old = p.pop("image", None)
        p["images"] = [old] if old else []
    return p


def handler(event, context):
    product_id = (event.get("pathParameters") or {}).get("id", "").strip()
    if not product_id:
        return error("product id required")

    table = get_products_table()
    source = table.get_item(Key={"id": product_id}).get("Item")
    if not source:
        return error("Product not found", 404)

    all_items = table.scan().get("Items", [])
    in_stock = [p for p in all_items
                if p.get("id") != product_id and int(p.get("stock", 0)) > 0]

    src_cat = source.get("category")
    same_cat = [p for p in in_stock if p.get("category") == src_cat] if src_cat else []
    others = [p for p in in_stock if p not in same_cat]

    related = (same_cat + others)[:MAX_RELATED]
    related = [_normalize(p) for p in related]
    return success(json.loads(json.dumps(related, cls=_DecimalEncoder)))
