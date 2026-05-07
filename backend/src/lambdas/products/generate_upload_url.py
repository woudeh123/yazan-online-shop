"""Generate a pre-signed S3 URL for product image upload (admin only).

Hardened:
- Admin-only (Cognito group check).
- Strict MIME whitelist (jpeg/png/webp/gif). No "image/svg+xml" — SVG is XSS-able.
- Server-enforced max content length via PUT policy condition (presign URL alone
  cannot enforce size; we wrap it in a generate_presigned_post-style condition).
- Random key under products/<uuid>/, filename only used for the suffix.
"""

import os
import re
import uuid

import boto3
from botocore.exceptions import ClientError

from shared.auth import is_admin
from shared.response import error, parse_body, success

BUCKET = os.environ["PRODUCT_IMAGES_BUCKET"]

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_filename(filename: str) -> str:
    name = SAFE_NAME_RE.sub("_", filename or "").strip("._-")
    if not name:
        name = "image"
    # Hard cap on filename length so we can't be tricked into massive S3 keys.
    return name[:120]


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    filename = str(body.get("filename") or "").strip()
    content_type = str(body.get("contentType") or "").strip().lower()

    if not filename:
        return error("filename is required")
    if content_type not in ALLOWED_CONTENT_TYPES:
        return error(
            "contentType must be one of: " + ", ".join(sorted(ALLOWED_CONTENT_TYPES)),
            400,
        )

    safe_name = _safe_filename(filename)
    key = f"products/{uuid.uuid4()}/{safe_name}"
    region = os.environ.get("AWS_REGION", "eu-central-1")

    s3 = boto3.client("s3", region_name=region)
    try:
        # generate_presigned_post lets us enforce max content length and the
        # exact Content-Type the client must send — generate_presigned_url does not.
        post = s3.generate_presigned_post(
            Bucket=BUCKET,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, MAX_BYTES],
            ],
            ExpiresIn=300,
        )
    except ClientError as e:
        print(f"Error generating presigned POST: {e}")
        return error("Failed to generate upload URL", 500)

    image_url = f"https://{BUCKET}.s3.{region}.amazonaws.com/{key}"
    return success(
        {
            "uploadUrl": post["url"],
            "fields": post["fields"],
            "imageUrl": image_url,
            "maxBytes": MAX_BYTES,
        }
    )
