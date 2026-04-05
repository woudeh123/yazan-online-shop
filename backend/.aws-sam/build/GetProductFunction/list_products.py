"""List all products."""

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
        table = get_products_table()
        result = table.scan()
        items = result.get("Items", [])

        # Convert Decimal to float for JSON serialization
        products = json.loads(json.dumps(items, cls=DecimalEncoder))

        return success(products)
    except Exception as e:
        print(f"Error listing products: {e}")
        return error("Failed to load products", 500)
