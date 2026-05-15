"""Create a PayPal order — called when user clicks PayPal button."""

import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import requests

from shared.auth import get_user_email, get_user_id
from shared.coupons import (
    coupon_is_active,
    discount_for,
    fetch_coupon,
)
from shared.dynamodb import get_orders_table, get_products_table
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import (
    ValidationError,
    optional_coupon_code,
    require_email,
    require_int,
    require_str,
)

MAX_ITEMS_PER_ORDER = 50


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

    # Per-user rate limit: bursting checkout button → PayPal abuse / DDB writes.
    rl = enforce_default(event, bucket="paypal_create", extra=user_id)
    if rl is not None:
        return rl

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    items = body.get("items", [])
    customer = body.get("customer", {})

    if not isinstance(items, list) or not items:
        return error("Order must contain at least one item")
    if len(items) > MAX_ITEMS_PER_ORDER:
        return error(f"Too many items (max {MAX_ITEMS_PER_ORDER} per order)", 400)
    if not isinstance(customer, dict):
        return error("customer object is required", 400)

    try:
        customer = {
            "name": require_str(customer.get("name"), "customer.name", max_len=120),
            "email": require_email(customer.get("email"), "customer.email"),
            "street": require_str(customer.get("street"), "customer.street", max_len=200),
            "zip": require_str(customer.get("zip"), "customer.zip", max_len=20),
            "city": require_str(customer.get("city"), "customer.city", max_len=120),
        }
    except ValidationError as e:
        return error(str(e), 400)

    products_table = get_products_table()
    order_items = []
    subtotal = Decimal("0")
    paypal_items = []

    for item in items:
        if not isinstance(item, dict):
            return error("Each item must be an object", 400)
        product_id = item.get("id")
        if not product_id or not isinstance(product_id, str) or len(product_id) > 64:
            return error("Each item must have a valid id")

        result = products_table.get_item(Key={"id": product_id})
        product = result.get("Item")
        if not product:
            return error(f"Product {product_id} not found", 404)

        try:
            quantity = require_int(item.get("quantity", 1), "quantity", min_val=1, max_val=100)
        except ValidationError as e:
            return error(str(e), 400)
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

    # Re-validate the coupon server-side, then re-charge PayPal for the
    # discounted amount — never trust the client's computed total.
    try:
        coupon_code = optional_coupon_code(body.get("couponCode"))
    except ValidationError as e:
        return error(str(e), 400)
    discount = Decimal("0")
    coupon_meta = None
    if coupon_code:
        coupon = fetch_coupon(coupon_code)
        is_valid, reason = coupon_is_active(coupon)
        if not is_valid:
            return error(reason or "Coupon ungültig.", 400)
        discount = discount_for(coupon, subtotal)
        # DynamoDB rejects floats — keep Decimals so this order can be
        # persisted directly (paypal_create does not round-trip through
        # Step Functions like create_order does).
        coupon_meta = {
            "code": coupon_code,
            "type": coupon.get("type"),
            "value": Decimal(str(coupon.get("value", 0) or 0)),
            "discount": discount,
        }

    total = subtotal - discount + shipping
    if total < 0:
        total = Decimal("0")

    # Create order in DynamoDB first
    order_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    order = {
        "userId": user_id,
        "orderId": order_id,
        "items": order_items,
        "customer": customer,
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "total": total,
        "paymentMethod": "paypal",
        "paymentStatus": "pending",
        "orderStatus": "pending",
        "userEmail": get_user_email(event) or customer.get("email", ""),
        "createdAt": now,
        "updatedAt": now,
    }
    if coupon_code:
        order["couponCode"] = coupon_code
    if coupon_meta:
        order["couponMeta"] = coupon_meta

    orders_table = get_orders_table()
    orders_table.put_item(Item=order)

    # Create PayPal order
    try:
        access_token = _get_paypal_access_token()
        base_url = _get_paypal_base_url()

        # PayPal needs the breakdown to add up exactly: item_total + shipping
        # - discount = amount.value. Otherwise it returns
        # UNPROCESSABLE_ENTITY / "ITEM_TOTAL_MISMATCH".
        breakdown = {
            "item_total": {"currency_code": "EUR", "value": f"{float(subtotal):.2f}"},
            "shipping": {"currency_code": "EUR", "value": f"{float(shipping):.2f}"},
        }
        if discount > 0:
            breakdown["discount"] = {
                "currency_code": "EUR",
                "value": f"{float(discount):.2f}",
            }

        paypal_order_body = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": order_id,
                    "amount": {
                        "currency_code": "EUR",
                        "value": f"{float(total):.2f}",
                        "breakdown": breakdown,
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
