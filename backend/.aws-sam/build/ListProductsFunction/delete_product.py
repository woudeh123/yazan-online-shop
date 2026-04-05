"""Delete a product (admin only)."""

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, success


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    product_id = event.get("pathParameters", {}).get("id")
    if not product_id:
        return error("Product ID is required")

    try:
        table = get_products_table()

        existing = table.get_item(Key={"id": product_id}).get("Item")
        if not existing:
            return error("Product not found", 404)

        table.delete_item(Key={"id": product_id})
        return success({"message": "Product deleted"})
    except Exception as e:
        print(f"Error deleting product: {e}")
        return error("Failed to delete product", 500)
