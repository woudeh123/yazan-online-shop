"""Update an existing product (admin only)."""

from datetime import datetime, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, parse_body, success


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    product_id = event.get("pathParameters", {}).get("id")
    if not product_id:
        return error("Product ID is required")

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

    try:
        table = get_products_table()

        # Verify product exists
        existing = table.get_item(Key={"id": product_id}).get("Item")
        if not existing:
            return error("Product not found", 404)

        table.update_item(
            Key={"id": product_id},
            UpdateExpression="SET #n = :name, price = :price, image = :image, description = :desc, category = :cat, updatedAt = :updated",
            ExpressionAttributeNames={"#n": "name"},
            ExpressionAttributeValues={
                ":name": name,
                ":price": Decimal(str(price)),
                ":image": image,
                ":desc": description,
                ":cat": category,
                ":updated": datetime.now(timezone.utc).isoformat(),
            },
        )

        updated = {
            "id": product_id,
            "name": name,
            "price": float(price),
            "image": image,
            "description": description,
            "category": category,
        }
        return success(updated)
    except Exception as e:
        print(f"Error updating product: {e}")
        return error("Failed to update product", 500)
