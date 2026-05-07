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
    """Upsert the order in the Orders table — preserves any pre-existing fields."""
    raw_payload = event.get("Payload", event)
    # DynamoDB rejects Python floats; round-trip through JSON to coerce every
    # numeric value (including nested ones inside items/customer) to Decimal.
    payload = json.loads(json.dumps(raw_payload), parse_float=Decimal)

    user_id = payload["userId"]
    items = payload["items"]
    customer = payload["customer"]
    subtotal = payload["subtotal"]
    shipping = payload["shipping"]
    total = payload["total"]
    payment_method = payload.get("paymentMethod", "paypal")
    paypal_order_id = payload.get("paypalOrderId")
    paypal_capture_id = payload.get("paypalCaptureId")
    paypal_capture_status = payload.get("paypalCaptureStatus")

    order_id = payload.get("orderId", str(uuid.uuid4()))
    now = datetime.now(timezone.utc).isoformat()
    created_at = payload.get("createdAt", now)

    update_expr_parts = [
        "#items = :items",
        "customer = :customer",
        "subtotal = :subtotal",
        "shipping = :shipping",
        "#total = :total",
        "paymentMethod = :paymentMethod",
        "paymentStatus = :paymentStatus",
        "orderStatus = :orderStatus",
        "userEmail = :userEmail",
        "updatedAt = :updatedAt",
        "createdAt = if_not_exists(createdAt, :createdAt)",
    ]
    expr_values = {
        ":items": items,
        ":customer": customer,
        ":subtotal": subtotal,
        ":shipping": shipping,
        ":total": total,
        ":paymentMethod": payment_method,
        ":paymentStatus": "paid",
        # Aligned with the new lifecycle: pending → paid → shipped → delivered.
        ":orderStatus": "paid",
        ":userEmail": customer.get("email", ""),
        ":updatedAt": now,
        ":createdAt": created_at,
    }
    if paypal_order_id:
        update_expr_parts.append("paypalOrderId = :paypalOrderId")
        expr_values[":paypalOrderId"] = paypal_order_id
    if paypal_capture_id:
        update_expr_parts.append("paypalCaptureId = :paypalCaptureId")
        expr_values[":paypalCaptureId"] = paypal_capture_id
    if paypal_capture_status:
        update_expr_parts.append("paypalCaptureStatus = :paypalCaptureStatus")
        expr_values[":paypalCaptureStatus"] = paypal_capture_status

    orders_table.update_item(
        Key={"userId": user_id, "orderId": order_id},
        UpdateExpression="SET " + ", ".join(update_expr_parts),
        ExpressionAttributeNames={"#items": "items", "#total": "total"},
        ExpressionAttributeValues=expr_values,
    )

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
        "orderStatus": "paid",
        "paypalOrderId": paypal_order_id,
        "paypalCaptureId": paypal_capture_id,
        "paypalCaptureStatus": paypal_capture_status,
        "userEmail": customer.get("email", ""),
        "createdAt": created_at,
        "updatedAt": now,
    }

    return json.loads(json.dumps(order, cls=DecimalEncoder))
