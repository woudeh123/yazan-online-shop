"""Admin endpoints for coupon management — single Lambda multiplexing GET/POST/DELETE
to keep the SAM template lean."""

import json
import os
from datetime import datetime, timezone
from decimal import Decimal

from shared.audit import log as audit_log
from shared.auth import get_user_email, get_user_id, is_admin
from shared.coupons import normalize_code
from shared.dynamodb import get_dynamodb
from shared.response import error, parse_body, success

COUPONS_TABLE = os.environ["COUPONS_TABLE"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _list(table):
    items = table.scan().get("Items", [])
    items.sort(key=lambda i: i.get("createdAt", ""), reverse=True)
    return success(json.loads(json.dumps(items, cls=_DecimalEncoder)))


def _create(table, body):
    code = normalize_code(body.get("code"))
    if not code or len(code) < 3:
        return error("Code must be at least 3 characters", 400)

    ctype = (body.get("type") or "").lower()
    if ctype not in {"percent", "fixed"}:
        return error("type must be 'percent' or 'fixed'", 400)

    try:
        value = Decimal(str(body.get("value")))
    except Exception:
        return error("value must be a number", 400)
    if value <= 0:
        return error("value must be > 0", 400)
    if ctype == "percent" and value > 100:
        return error("percent value can't exceed 100", 400)

    max_uses = body.get("maxUses")
    if max_uses is not None:
        try:
            max_uses = int(max_uses)
            if max_uses < 1:
                return error("maxUses must be >= 1", 400)
        except (TypeError, ValueError):
            return error("maxUses must be an integer", 400)

    expires_at = body.get("expiresAt") or None  # ISO string or null

    item = {
        "code": code,
        "type": ctype,
        "value": value,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "usedCount": 0,
    }
    if max_uses is not None:
        item["maxUses"] = max_uses
    if expires_at:
        item["expiresAt"] = expires_at

    # Use ConditionExpression so we don't accidentally overwrite an existing
    # code (admin must DELETE first to recreate, prevents typos clobbering
    # active campaigns).
    try:
        table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(code)",
        )
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return error("Code existiert bereits", 409)

    return success(json.loads(json.dumps(item, cls=_DecimalEncoder)), 201)


def _delete(table, path_params):
    code = normalize_code((path_params or {}).get("code"))
    if not code:
        return error("code required")
    table.delete_item(Key={"code": code})
    return success({"code": code, "deleted": True})


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    method = (event.get("requestContext", {})
                   .get("http", {})
                   .get("method", "GET")).upper()
    table = get_dynamodb().Table(COUPONS_TABLE)

    actor_id = get_user_id(event) or ""
    actor_email = get_user_email(event)

    if method == "GET":
        return _list(table)
    if method == "POST":
        body = parse_body(event) or {}
        result = _create(table, body)
        if result.get("statusCode") == 201:
            audit_log(actor_id, actor_email, "coupon.create", "coupon",
                      normalize_code(body.get("code")),
                      {"type": body.get("type"), "value": str(body.get("value"))})
        return result
    if method == "DELETE":
        result = _delete(table, event.get("pathParameters"))
        if result.get("statusCode") == 200:
            audit_log(actor_id, actor_email, "coupon.delete", "coupon",
                      normalize_code((event.get("pathParameters") or {}).get("code")))
        return result
    return error(f"Method {method} not supported", 405)
