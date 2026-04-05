"""Get a single product by ID."""

from shared.dynamodb import get_products_table
from shared.response import success, error
from decimal import Decimal
import json


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    try:
        product_id = event.get("pathParameters", {}).get("id")
        if not product_id:
            return error("Product ID is required", 400)

        table = get_products_table()
        result = table.get_item(Key={"id": product_id})
        item = result.get("Item")

        if not item:
            return error("Product not found", 404)

        product = json.loads(json.dumps(item, cls=DecimalEncoder))
        return success(product)
    except Exception as e:
        print(f"Error getting product: {e}")
        return error("Failed to get product", 500)
