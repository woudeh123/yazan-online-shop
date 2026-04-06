"""Generate a pre-signed S3 URL for product image upload (admin only)."""

import os
import uuid

import boto3
from botocore.exceptions import ClientError

from shared.auth import is_admin
from shared.response import error, parse_body, success

BUCKET = os.environ["PRODUCT_IMAGES_BUCKET"]


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    filename = body.get("filename", "").strip()
    content_type = body.get("contentType", "").strip()

    if not filename:
        return error("filename is required")
    if not content_type or not content_type.startswith("image/"):
        return error("contentType must be an image MIME type")

    # Sanitize filename: strip path traversal and slashes
    safe_name = filename.replace("..", "").replace("/", "").replace("\\", "")
    if not safe_name:
        safe_name = "image"

    key = f"products/{uuid.uuid4()}/{safe_name}"
    region = os.environ.get("AWS_REGION", "eu-central-1")

    s3 = boto3.client("s3", region_name=region)
    try:
        upload_url = s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": BUCKET, "Key": key, "ContentType": content_type},
            ExpiresIn=300,
        )
    except ClientError as e:
        print(f"Error generating presigned URL: {e}")
        return error("Failed to generate upload URL", 500)

    image_url = f"https://{BUCKET}.s3.{region}.amazonaws.com/{key}"
    return success({"uploadUrl": upload_url, "imageUrl": image_url})
