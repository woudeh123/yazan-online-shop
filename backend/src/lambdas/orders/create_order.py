"""Create a new order — validates input, then triggers the Step Functions workflow."""

import json
import uuid
import os
from datetime import datetime, timezone
from decimal import Decimal

import boto3

from shared.auth import get_user_email, get_user_id
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success

sfn = boto3.client("stepfunctions")
ORDER_WORKFLOW_ARN = os.environ.get("ORDER_WORKFLOW_ARN", "")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "dev")


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    items = body.get("items", [])
    customer = body.get("customer", {})
    payment_method = body.get("paymentMethod", "paypal")
    paypal_order_id = body.get("paypalOrderId")

    if payment_method == "mock":
        if ENVIRONMENT == "prod":
            return error("Mock payments are not allowed in production", 403)
        paypal_order_id = f"MOCK-{uuid.uuid4()}"

    if not items:
        return error("Order must contain at least one item")

    required_fields = ["name", "email", "street", "zip", "city"]
    for field in required_fields:
        if not customer.get(field, "").strip():
            return error(f"Customer {field} is required")

    # Validate items against products table and calculate total
    products_table = get_products_table()
    order_items = []
    subtotal = Decimal("0")

    for item in items:
        product_id = item.get("id")
        if not product_id:
            return error("Each item must have an id")

        result = products_table.get_item(Key={"id": product_id})
        product = result.get("Item")
        if not product:
            return error(f"Product {product_id} not found", 404)

        quantity = int(item.get("quantity", 1))
        item_total = product["price"] * quantity
        subtotal += item_total

        order_items.append(
            {
                "productId": product_id,
                "name": product["name"],
                "price": product["price"],
                "quantity": quantity,
            }
        )

    shipping = Decimal("0") if subtotal >= 500 else Decimal("9.99")
    total = subtotal + shipping

    order_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    # Build workflow input
    workflow_input = {
        "orderId": order_id,
        "userId": user_id,
        "items": order_items,
        "customer": customer,
        "subtotal": float(subtotal),
        "shipping": float(shipping),
        "total": float(total),
        "paymentMethod": payment_method,
        "paypalOrderId": paypal_order_id,
        "userEmail": get_user_email(event) or customer.get("email", ""),
        "createdAt": now,
    }

    try:
        sfn.start_sync_execution(
            stateMachineArn=ORDER_WORKFLOW_ARN,
            name=f"order-{order_id}",
            input=json.dumps(workflow_input, cls=DecimalEncoder),
        )

        return success(
            {
                "orderId": order_id,
                "status": "confirmed",
                "total": float(total),
            },
            201,
        )
    except Exception as e:
        print(f"Workflow execution failed: {e}")
        return error("Order processing failed", 500)
