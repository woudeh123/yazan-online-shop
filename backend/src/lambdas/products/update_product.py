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
    description = body.get("description", "").strip()
    category = body.get("category", "").strip()
    stock = body.get("stock")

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

    try:
        table = get_products_table()
        existing = table.get_item(Key={"id": product_id}).get("Item")
        if not existing:
            return error("Product not found", 404)

        # Saving a product with stock 0 means it's gone — drop it instead of
        # leaving an unsellable row that the admin then has to clean up.
        if stock is not None and int(stock) <= 0:
            table.delete_item(Key={"id": product_id})
            return success({"id": product_id, "deleted": True})

        update_expr = (
            "SET #n = :name, price = :price, images = :images, "
            "description = :desc, category = :cat, updatedAt = :updated"
        )
        expr_values = {
            ":name": name,
            ":price": Decimal(str(price)),
            ":images": images,
            ":desc": description,
            ":cat": category,
            ":updated": datetime.now(timezone.utc).isoformat(),
        }

        if stock is not None:
            update_expr += ", stock = :stock"
            expr_values[":stock"] = int(stock)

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
            updated["stock"] = int(stock)
        return success(updated)
    except Exception as e:
        print(f"Error updating product: {e}")
        return error("Failed to update product", 500)
