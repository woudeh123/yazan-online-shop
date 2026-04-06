"""Step Function worker: Create order record in DynamoDB."""

import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3

dynamodb = boto3.resource("dynamodb")
orders_table = dynamodb.Table(os.environ["ORDERS_TABLE"])


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    """Write the order to the Orders table."""
    payload = event.get("Payload", event)

    user_id = payload["userId"]
    items = payload["items"]
    customer = payload["customer"]
    subtotal = Decimal(str(payload["subtotal"]))
    shipping = Decimal(str(payload["shipping"]))
    total = Decimal(str(payload["total"]))
    payment_method = payload.get("paymentMethod", "paypal")
    paypal_order_id = payload.get("paypalOrderId")

    order_id = payload.get("orderId", str(uuid.uuid4()))
    now = datetime.now(timezone.utc).isoformat()

    order = {
        "userId": user_id,
        "orderId": order_id,
        "items": items,
        "customer": customer,
        "subtotal": subtotal,
        "shipping": shipping,
        "total": total,
        "paymentMethod": payment_method,
        "paymentStatus": "paid",
        "orderStatus": "confirmed",
        "paypalOrderId": paypal_order_id,
        "userEmail": customer.get("email", ""),
        "createdAt": now,
        "updatedAt": now,
    }

    orders_table.put_item(Item=order)

    return json.loads(json.dumps(order, cls=DecimalEncoder))
