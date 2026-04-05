"""List orders for the authenticated user."""

import json
from decimal import Decimal

from shared.auth import get_user_id, is_admin
from shared.dynamodb import get_orders_table
from shared.response import error, success


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    try:
        table = get_orders_table()

        if is_admin(event):
            # Admins can see all orders
            result = table.scan()
        else:
            result = table.query(
                KeyConditionExpression="userId = :uid",
                ExpressionAttributeValues={":uid": user_id},
            )

        items = result.get("Items", [])
        # Sort by createdAt descending
        items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)

        orders = json.loads(json.dumps(items, cls=DecimalEncoder))
        return success(orders)
    except Exception as e:
        print(f"Error listing orders: {e}")
        return error("Failed to list orders", 500)
