"""Create a new product (admin only)."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    name = body.get("name", "").strip()
    price = body.get("price")
    description = body.get("description", "").strip()
    category = body.get("category", "").strip()
    stock = body.get("stock", 0)

    # Accept images as a list (new) or single image string (legacy)
    raw_images = body.get("images", body.get("image", []))
    if isinstance(raw_images, str):
        raw_images = [raw_images] if raw_images.strip() else []
    images = [img.strip() for img in raw_images if isinstance(img, str) and img.strip()]

    if not name:
        return error("Product name is required")
    if not price or float(price) <= 0:
        return error("Valid price is required")
    if not images:
        return error("At least one product image is required")
    if not description:
        return error("Description is required")

    product = {
        "id": str(uuid.uuid4()),
        "name": name,
        "price": Decimal(str(price)),
        "images": images,
        "description": description,
        "category": category,
        "stock": int(stock),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }

    try:
        table = get_products_table()
        table.put_item(Item=product)
        product["price"] = float(product["price"])
        return success(product, 201)
    except Exception as e:
        print(f"Error creating product: {e}")
        return error("Failed to create product", 500)
