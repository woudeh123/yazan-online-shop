"""Delete a product and its S3 images (admin only)."""

import os

import boto3

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, success

BUCKET = os.environ.get("PRODUCT_IMAGES_BUCKET", "")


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

        # Delete S3 images before removing the DynamoDB record
        images = existing.get("images") or []
        if BUCKET and images:
            s3 = boto3.client("s3")
            for image_url in images:
                try:
                    # URL format: https://{bucket}.s3.{region}.amazonaws.com/{key}
                    key = image_url.split(".amazonaws.com/", 1)[-1]
                    if key and not key.startswith("http"):
                        s3.delete_object(Bucket=BUCKET, Key=key)
                except Exception as e:
                    print(f"Warning: could not delete S3 image {image_url}: {e}")

        table.delete_item(Key={"id": product_id})
        return success({"message": "Product deleted"})
    except Exception as e:
        print(f"Error deleting product: {e}")
        return error("Failed to delete product", 500)
