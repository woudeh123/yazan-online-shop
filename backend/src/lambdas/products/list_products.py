"""List all products."""

import json
from decimal import Decimal

from shared.dynamodb import get_products_table
from shared.response import error, success


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _normalize(product: dict) -> dict:
    """Ensure every product has an `images` list (migrates old `image` field)."""
    if "images" not in product:
        old = product.pop("image", None)
        product["images"] = [old] if old else []
    return product


def handler(event, context):
    try:
        table = get_products_table()
        result = table.scan()
        items = result.get("Items", [])

        products = json.loads(json.dumps(items, cls=DecimalEncoder))
        products = [_normalize(p) for p in products]

        return success(products)
    except Exception as e:
        print(f"Error listing products: {e}")
        return error("Failed to load products", 500)
