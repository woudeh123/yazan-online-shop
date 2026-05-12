"""Update an existing product (admin only)."""

import os
from datetime import datetime, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success
from shared.validation import (
    ValidationError,
    optional_str,
    require_decimal,
    require_int,
    require_str,
)

PRODUCT_IMAGES_BUCKET = os.environ.get("PRODUCT_IMAGES_BUCKET", "")


def _is_safe_image_url(url: str) -> bool:
    if not url.startswith("https://"):
        return False
    if PRODUCT_IMAGES_BUCKET and f"{PRODUCT_IMAGES_BUCKET}.s3." in url:
        return True
    return url.startswith("https://images.unsplash.com/")


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    product_id = (event.get("pathParameters") or {}).get("id", "").strip()
    if not product_id or len(product_id) > 64:
        return error("Valid product ID required")

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    try:
        name = require_str(body.get("name"), "name", max_len=200)
        price = require_decimal(body.get("price"), "price", min_val=0.01, max_val=1_000_000)
        description = optional_str(body.get("description"), "description", max_len=5000)
        category = optional_str(body.get("category"), "category", max_len=80)
        stock_raw = body.get("stock")
        if stock_raw is not None:
            stock = require_int(stock_raw, "stock", min_val=0, max_val=100_000)
        else:
            stock = None
        cost_raw = body.get("cost")
        cost: Decimal | None
        if cost_raw is None or cost_raw == "":
            cost = None
        else:
            cost = require_decimal(cost_raw, "cost", min_val=0, max_val=1_000_000)
    except ValidationError as e:
        return error(str(e), 400)

    raw_images = body.get("images", body.get("image", []))
    if isinstance(raw_images, str):
        raw_images = [raw_images] if raw_images.strip() else []
    if not isinstance(raw_images, list):
        return error("images must be a list", 400)
    images = [img.strip() for img in raw_images if isinstance(img, str) and img.strip()]
    if not images:
        return error("At least one product image is required")
    if len(images) > 15:
        return error("Maximum 15 images per product", 400)
    for img in images:
        if not _is_safe_image_url(img):
            return error(f"Image URL not allowed: {img[:80]}", 400)

    try:
        table = get_products_table()
        existing = table.get_item(Key={"id": product_id}).get("Item")
        if not existing:
            return error("Product not found", 404)

        # Saving with stock 0 retires the product.
        if stock is not None and stock <= 0:
            table.delete_item(Key={"id": product_id})
            return success({"id": product_id, "deleted": True})

        update_expr = (
            "SET #n = :name, price = :price, images = :images, "
            "description = :desc, category = :cat, updatedAt = :updated"
        )
        expr_values = {
            ":name": name,
            ":price": price,
            ":images": images,
            ":desc": description,
            ":cat": category,
            ":updated": datetime.now(timezone.utc).isoformat(),
        }

        if stock is not None:
            update_expr += ", stock = :stock"
            expr_values[":stock"] = stock

        if cost is not None:
            update_expr += ", cost = :cost"
            expr_values[":cost"] = cost

        table.update_item(
            Key={"id": product_id},
            UpdateExpression=update_expr,
            ExpressionAttributeNames={"#n": "name"},
            ExpressionAttributeValues=expr_values,
        )

        updated = {
            "id": product_id,
            "name": name,
            "price": float(price),
            "images": images,
            "description": description,
            "category": category,
        }
        if stock is not None:
            updated["stock"] = stock
        if cost is not None:
            updated["cost"] = float(cost)
        return success(updated)
    except Exception as e:
        print(f"Error updating product: {e}")
        return error("Failed to update product", 500)
