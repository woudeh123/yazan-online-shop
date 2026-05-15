"""Create a new order — validates input, then triggers the Step Functions workflow."""

import json
import uuid
import os
from datetime import datetime, timezone
from decimal import Decimal

import boto3

from shared.auth import get_user_email, get_user_id
from shared.coupons import (
    coupon_is_active,
    discount_for,
    fetch_coupon,
    increment_usage,
    normalize_code,
)
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success
from shared.validation import (
    ValidationError,
    optional_coupon_code,
    require_email,
    require_int,
    require_str,
)

sfn = boto3.client("stepfunctions")
ORDER_WORKFLOW_ARN = os.environ.get("ORDER_WORKFLOW_ARN", "")
MAX_ITEMS_PER_ORDER = 50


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

    if not isinstance(items, list) or not items:
        return error("Order must contain at least one item")
    if len(items) > MAX_ITEMS_PER_ORDER:
        return error(f"Too many items (max {MAX_ITEMS_PER_ORDER} per order)", 400)
    if payment_method not in {"paypal", "bank_transfer"}:
        return error("paymentMethod must be paypal or bank_transfer", 400)
    if paypal_order_id is not None and (
        not isinstance(paypal_order_id, str) or len(paypal_order_id) > 64
    ):
        return error("paypalOrderId malformed", 400)

    if not isinstance(customer, dict):
        return error("customer object is required", 400)

    try:
        customer_clean = {
            "name": require_str(customer.get("name"), "customer.name", max_len=120),
            "email": require_email(customer.get("email"), "customer.email"),
            "street": require_str(customer.get("street"), "customer.street", max_len=200),
            "zip": require_str(customer.get("zip"), "customer.zip", max_len=20),
            "city": require_str(customer.get("city"), "customer.city", max_len=120),
        }
    except ValidationError as e:
        return error(str(e), 400)
    customer = customer_clean

    products_table = get_products_table()
    order_items = []
    subtotal = Decimal("0")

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

    shipping = Decimal("0")

    # Optional discount code — server-side re-validation so a tampered client
    # can't sneak a free order past us. Reject obviously bogus shapes early so
    # we don't burn a DDB read on `<script>` etc.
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
        coupon_meta = {
            "code": coupon_code,
            "type": coupon.get("type"),
            "value": float(coupon.get("value", 0) or 0),
            "discount": float(discount),
        }

    total = subtotal - discount + shipping
    if total < 0:
        total = Decimal("0")

    order_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    # Build workflow input. `currency` + `total` together let validate_payment
    # do the hard equality check on the captured PayPal amount.
    workflow_input = {
        "orderId": order_id,
        "userId": user_id,
        "items": order_items,
        "customer": customer,
        "subtotal": float(subtotal),
        "discount": float(discount),
        "couponCode": coupon_code or None,
        "couponMeta": coupon_meta,
        "shipping": float(shipping),
        "total": float(total),
        "currency": "EUR",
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

        # Best-effort usage counter — if it fails (race / DDB blip), the order
        # is already saved so we don't fail the customer's checkout for it.
        if coupon_code:
            try:
                increment_usage(coupon_code)
            except Exception as e:
                print(f"coupon usage increment failed for {coupon_code}: {e}")

        return success(
            {
                "orderId": order_id,
                "status": "confirmed",
                "total": float(total),
                "discount": float(discount),
            },
            201,
        )
    except Exception as e:
        print(f"Workflow execution failed: {e}")
        return error("Order processing failed", 500)
