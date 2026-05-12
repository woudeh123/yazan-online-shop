"""Admin personal-assistant CRUD: tasks, reminders, goals, notes.

Single Lambda that dispatches on (method, route) — same pattern as
`admin_insights.py` — so we keep one IAM role, one log group, one set of
env vars for a small, cohesive feature.

Routes handled (all admin-only):
  GET    /admin/todos                 → list the caller's items
  POST   /admin/todos                 → create
  PATCH  /admin/todos/{itemId}        → partial update (status, fields, image add/remove)
  DELETE /admin/todos/{itemId}        → delete
  POST   /admin/todos/upload-url      → pre-signed S3 POST for an image attachment

Items are scoped per admin via `userId = sub`. Lists are bounded by the
single admin's history; Query by PK is O(1) lookup so no scan.
"""

import json
import os
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

from shared.auth import get_user_id, is_admin
from shared.dynamodb import get_todos_table
from shared.response import error, parse_body, success

BUCKET = os.environ["PRODUCT_IMAGES_BUCKET"]
REGION = os.environ.get("AWS_REGION", "eu-central-1")

ALLOWED_TYPES = {"task", "reminder", "goal", "note"}
ALLOWED_STATUSES = {"open", "done", "archived"}
ALLOWED_PRIORITIES = {"low", "med", "high"}

ALLOWED_CONTENT_TYPES = {
    "image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif",
}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB

MAX_TITLE = 200
MAX_DESC = 5000
MAX_TAG_LEN = 32
MAX_TAGS = 10
MAX_IMAGES = 10
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _json(payload, status=200):
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)), status)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_filename(filename: str) -> str:
    name = SAFE_NAME_RE.sub("_", filename or "").strip("._-")
    if not name:
        name = "image"
    return name[:120]


def _validate_item(body: dict, *, partial: bool) -> tuple[dict, str | None]:
    """Validate and normalize the input body.

    `partial=True` skips required-field checks for PATCH — only validates
    the fields that are actually present so callers can do narrow updates
    (e.g. just `{status: "done"}`).
    """
    out: dict = {}

    if "title" in body or not partial:
        title = str(body.get("title") or "").strip()
        if not title:
            return {}, "title is required"
        if len(title) > MAX_TITLE:
            return {}, f"title must be ≤ {MAX_TITLE} chars"
        out["title"] = title

    if "type" in body or not partial:
        t = str(body.get("type") or "task").lower()
        if t not in ALLOWED_TYPES:
            return {}, f"type must be one of: {sorted(ALLOWED_TYPES)}"
        out["type"] = t

    if "status" in body:
        s = str(body.get("status") or "").lower()
        if s not in ALLOWED_STATUSES:
            return {}, f"status must be one of: {sorted(ALLOWED_STATUSES)}"
        out["status"] = s
    elif not partial:
        out["status"] = "open"

    if "priority" in body:
        p = str(body.get("priority") or "").lower()
        if p not in ALLOWED_PRIORITIES:
            return {}, f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}"
        out["priority"] = p
    elif not partial:
        out["priority"] = "med"

    if "description" in body:
        desc = str(body.get("description") or "").strip()
        if len(desc) > MAX_DESC:
            return {}, f"description must be ≤ {MAX_DESC} chars"
        out["description"] = desc

    if "dueDate" in body:
        due = str(body.get("dueDate") or "").strip()
        if due and not ISO_DATE_RE.match(due):
            return {}, "dueDate must be YYYY-MM-DD"
        out["dueDate"] = due or None

    if "tags" in body:
        raw_tags = body.get("tags") or []
        if not isinstance(raw_tags, list):
            return {}, "tags must be an array"
        clean = []
        for t in raw_tags[:MAX_TAGS]:
            s = str(t or "").strip().lower()
            if 0 < len(s) <= MAX_TAG_LEN:
                clean.append(s)
        out["tags"] = clean

    if "images" in body:
        raw_images = body.get("images") or []
        if not isinstance(raw_images, list):
            return {}, "images must be an array"
        clean = [
            str(u).strip()
            for u in raw_images[:MAX_IMAGES]
            if isinstance(u, str) and u.strip()
        ]
        # Image URLs are written by the upload-url step (same bucket). We
        # don't accept arbitrary http URLs to avoid the UI rendering
        # attacker-controlled assets.
        for u in clean:
            if not u.startswith(f"https://{BUCKET}.s3."):
                return {}, "images must be URLs from the project image bucket"
        out["images"] = clean

    return out, None


# ── Route handlers ──────────────────────────────────────────────────────────

def _list(event) -> dict:
    user_id = get_user_id(event)
    table = get_todos_table()
    resp = table.query(
        KeyConditionExpression="userId = :u",
        ExpressionAttributeValues={":u": user_id},
    )
    items = resp.get("Items", []) or []
    # Newest first; clients can re-sort. Status tab filtering happens in UI.
    items.sort(key=lambda r: r.get("createdAt", ""), reverse=True)
    return _json({"items": items})


def _create(event) -> dict:
    user_id = get_user_id(event)
    body = parse_body(event) or {}
    item, err = _validate_item(body, partial=False)
    if err:
        return error(err, 400)

    now = _now_iso()
    item.update({
        "userId": user_id,
        "itemId": str(uuid.uuid4()),
        "createdAt": now,
        "updatedAt": now,
    })
    item.setdefault("images", [])
    item.setdefault("tags", [])

    get_todos_table().put_item(Item=item)
    return _json(item, 201)


def _update(event) -> dict:
    user_id = get_user_id(event)
    item_id = (event.get("pathParameters") or {}).get("itemId") or ""
    if not item_id:
        return error("itemId required", 400)

    body = parse_body(event) or {}
    patch, err = _validate_item(body, partial=True)
    if err:
        return error(err, 400)
    if not patch:
        return error("no valid fields to update", 400)

    patch["updatedAt"] = _now_iso()

    # Build the UpdateExpression dynamically — DynamoDB doesn't support
    # "merge this dict for me", so we walk the keys.
    expr_parts = []
    names = {}
    values = {}
    for i, (k, v) in enumerate(patch.items()):
        nk = f"#k{i}"
        vk = f":v{i}"
        names[nk] = k
        values[vk] = v
        expr_parts.append(f"{nk} = {vk}")

    try:
        resp = get_todos_table().update_item(
            Key={"userId": user_id, "itemId": item_id},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ConditionExpression="attribute_exists(itemId)",
            ReturnValues="ALL_NEW",
        )
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return error("Item not found", 404)
        raise

    return _json(resp.get("Attributes") or {})


def _delete(event) -> dict:
    user_id = get_user_id(event)
    item_id = (event.get("pathParameters") or {}).get("itemId") or ""
    if not item_id:
        return error("itemId required", 400)

    get_todos_table().delete_item(Key={"userId": user_id, "itemId": item_id})
    # Note: we deliberately do NOT delete the associated S3 image objects.
    # Storage cost is negligible (admin-only feature, single user) and
    # keeping them avoids a half-deleted state if the S3 delete fails. A
    # nightly cleanup Lambda can sweep orphans later if needed.
    return success({"deleted": True})


def _upload_url(event) -> dict:
    """Pre-signed POST so the browser can upload one image directly to S3.

    Same pattern as products/generate_upload_url.py but with a `todos/`
    key prefix so we never accidentally surface a todo screenshot in the
    public product gallery."""
    user_id = get_user_id(event)
    body = parse_body(event) or {}

    filename = str(body.get("filename") or "").strip()
    content_type = str(body.get("contentType") or "").strip().lower()

    if not filename:
        return error("filename is required", 400)
    if content_type not in ALLOWED_CONTENT_TYPES:
        return error(
            "contentType must be one of: " + ", ".join(sorted(ALLOWED_CONTENT_TYPES)),
            400,
        )

    safe_name = _safe_filename(filename)
    key = f"todos/{user_id}/{uuid.uuid4()}/{safe_name}"

    s3 = boto3.client("s3", region_name=REGION)
    try:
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
        print(f"todos upload-url presign failed: {e}")
        return error("Failed to generate upload URL", 500)

    image_url = f"https://{BUCKET}.s3.{REGION}.amazonaws.com/{key}"
    return success({
        "uploadUrl": post["url"],
        "fields": post["fields"],
        "imageUrl": image_url,
        "maxBytes": MAX_BYTES,
    })


# ── Dispatcher ──────────────────────────────────────────────────────────────

def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    method = (event.get("requestContext", {}).get("http", {}).get("method") or "").upper()
    route_key = event.get("routeKey", "")

    if method == "POST" and "/upload-url" in route_key:
        return _upload_url(event)
    if method == "GET" and route_key.endswith("/admin/todos"):
        return _list(event)
    if method == "POST" and route_key.endswith("/admin/todos"):
        return _create(event)
    if method == "PATCH" and "/admin/todos/{itemId}" in route_key:
        return _update(event)
    if method == "DELETE" and "/admin/todos/{itemId}" in route_key:
        return _delete(event)

    return error("Route not found", 404)
