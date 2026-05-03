"""Create a PayPal order — called when user clicks PayPal button."""

import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import requests

from shared.auth import get_user_email, get_user_id
from shared.dynamodb import get_orders_table, get_products_table
from shared.response import error, parse_body, success


def _get_paypal_base_url():
    mode = os.environ.get("PAYPAL_MODE", "sandbox")
    if mode == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


def _get_paypal_access_token():
    client_id = os.environ["PAYPAL_CLIENT_ID"]
    client_secret = os.environ["PAYPAL_CLIENT_SECRET"]
    base_url = _get_paypal_base_url()

    resp = requests.post(
        f"{base_url}/v1/oauth2/token",
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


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

    if not items:
        return error("Order must contain at least one item")

    required_fields = ["name", "email", "street", "zip", "city"]
    for field in required_fields:
        if not customer.get(field, "").strip():
            return error(f"Customer {field} is required")

    # Validate and price items from DynamoDB
    products_table = get_products_table()
    order_items = []
    subtotal = Decimal("0")
    paypal_items = []

    for item in items:
        product_id = item.get("id")
        if not product_id:
            return error("Each item must have an id")

        result = products_table.get_item(Key={"id": product_id})
        product = result.get("Item")
        if not product:
            return error(f"Product {product_id} not found", 404)

        quantity = int(item.get("quantity", 1))
        available = int(product.get("stock", 0))
        if available < quantity:
            return error(
                f"'{product.get('name', product_id)}' ist nicht mehr verfügbar "
                f"(noch {available} auf Lager).",
                409,
            )

        price = product["price"]
        item_total = price * quantity
        subtotal += item_total

        order_items.append(
            {
                "productId": product_id,
                "name": product["name"],
                "price": price,
                "quantity": quantity,
            }
        )

        paypal_items.append(
            {
                "name": product["name"][:127],
                "quantity": str(quantity),
                "unit_amount": {"currency_code": "EUR", "value": f"{float(price):.2f}"},
            }
        )

    shipping = Decimal("0")
    total = subtotal + shipping

    # Create order in DynamoDB first
    order_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    order = {
        "userId": user_id,
        "orderId": order_id,
        "items": order_items,
        "customer": customer,
        "subtotal": subtotal,
        "shipping": shipping,
        "total": total,
        "paymentMethod": "paypal",
        "paymentStatus": "pending",
        "orderStatus": "created",
        "userEmail": get_user_email(event) or customer.get("email", ""),
        "createdAt": now,
        "updatedAt": now,
    }

    orders_table = get_orders_table()
    orders_table.put_item(Item=order)

    # Create PayPal order
    try:
        access_token = _get_paypal_access_token()
        base_url = _get_paypal_base_url()

        paypal_order_body = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": order_id,
                    "amount": {
                        "currency_code": "EUR",
                        "value": f"{float(total):.2f}",
                        "breakdown": {
                            "item_total": {
                                "currency_code": "EUR",
                                "value": f"{float(subtotal):.2f}",
                            },
                            "shipping": {
                                "currency_code": "EUR",
                                "value": f"{float(shipping):.2f}",
                            },
                        },
                    },
                    "items": paypal_items,
                }
            ],
        }

        resp = requests.post(
            f"{base_url}/v2/checkout/orders",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            json=paypal_order_body,
            timeout=15,
        )
        resp.raise_for_status()
        paypal_order = resp.json()

        # Store PayPal order ID
        orders_table.update_item(
            Key={"userId": user_id, "orderId": order_id},
            UpdateExpression="SET paypalOrderId = :ppid, updatedAt = :now",
            ExpressionAttributeValues={
                ":ppid": paypal_order["id"],
                ":now": now,
            },
        )

        return success(
            {
                "orderId": order_id,
                "paypalOrderId": paypal_order["id"],
            }
        )
    except requests.exceptions.RequestException as e:
        print(f"PayPal API error: {e}")
        # Mark order as failed
        orders_table.update_item(
            Key={"userId": user_id, "orderId": order_id},
            UpdateExpression="SET paymentStatus = :s, updatedAt = :now",
            ExpressionAttributeValues={
                ":s": "failed",
                ":now": now,
            },
        )
        return error("Failed to create PayPal order", 502)
    except Exception as e:
        print(f"Unexpected error: {e}")
        return error("Internal server error", 500)
