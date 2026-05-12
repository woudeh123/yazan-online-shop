"""Create a new product (admin only)."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success

MAX_NAME_LEN = 200
MAX_DESC_LEN = 5000
MAX_CATEGORY_LEN = 60
MAX_PRICE = Decimal("100000")
MAX_STOCK = 10000
MAX_IMAGES = 15


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    name = str(body.get("name") or "").strip()[:MAX_NAME_LEN]
    price_raw = body.get("price")
    cost_raw = body.get("cost")
    description = str(body.get("description") or "").strip()[:MAX_DESC_LEN]
    category = str(body.get("category") or "").strip()[:MAX_CATEGORY_LEN]
    stock_raw = body.get("stock", 0)

    try:
        price = Decimal(str(price_raw))
    except (InvalidOperation, TypeError):
        return error("price must be a valid number", 400)
    if price <= 0 or price > MAX_PRICE:
        return error(f"price must be between 0 and {MAX_PRICE}", 400)

    cost = Decimal("0")
    if cost_raw not in (None, ""):
        try:
            cost = Decimal(str(cost_raw))
        except (InvalidOperation, TypeError):
            return error("cost must be a valid number", 400)
        if cost < 0 or cost > MAX_PRICE:
            return error(f"cost must be between 0 and {MAX_PRICE}", 400)

    try:
        stock = int(stock_raw)
    except (TypeError, ValueError):
        return error("stock must be an integer", 400)
    if stock < 0 or stock > MAX_STOCK:
        return error(f"stock must be between 0 and {MAX_STOCK}", 400)

    # Accept images as a list (new) or single image string (legacy)
    raw_images = body.get("images", body.get("image", []))
    if isinstance(raw_images, str):
        raw_images = [raw_images] if raw_images.strip() else []
    images = [img.strip() for img in raw_images if isinstance(img, str) and img.strip()][:MAX_IMAGES]

    if not name:
        return error("Product name is required")
    if not images:
        return error("At least one product image is required")
    if not description:
        return error("Description is required")

    product = {
        "id": str(uuid.uuid4()),
        "name": name,
        "price": Decimal(str(price)),
        "cost": Decimal(str(cost)),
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
        product["cost"] = float(product["cost"])
        return success(product, 201)
    except Exception as e:
        print(f"Error creating product: {e}")
        return error("Failed to create product", 500)
