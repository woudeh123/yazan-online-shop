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
    image = body.get("image", "").strip()
    description = body.get("description", "").strip()
    category = body.get("category", "").strip()

    if not name:
        return error("Product name is required")
    if not price or float(price) <= 0:
        return error("Valid price is required")
    if not description:
        return error("Description is required")

    product = {
        "id": str(uuid.uuid4()),
        "name": name,
        "price": Decimal(str(price)),
        "image": image,
        "description": description,
        "category": category,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }

    try:
        table = get_products_table()
        table.put_item(Item=product)

        # Return with float price for JSON
        product["price"] = float(product["price"])
        return success(product, 201)
    except Exception as e:
        print(f"Error creating product: {e}")
        return error("Failed to create product", 500)
