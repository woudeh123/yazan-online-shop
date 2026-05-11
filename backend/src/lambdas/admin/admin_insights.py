"""Admin endpoint: lightweight CRUD for AdSpend + monthly Goals.

A single Lambda dispatching on (method, path) — same pattern as
admin_coupons. AdSpend is one row per (date, channel); Goals is one row
per month ("YYYY-MM"). Both are admin-only and low-volume so a plain
scan / get_item is enough.
"""

import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from shared.auth import is_admin
from shared.dynamodb import get_ad_spend_table, get_goals_table
from shared.response import error, parse_body, success

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_\-]{1,32}$")
_MAX_AMOUNT = Decimal("100000")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _json(payload, status=200):
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)), status)


def _list_ad_spend():
    table = get_ad_spend_table()
    items = table.scan().get("Items", [])
    items.sort(key=lambda r: (r.get("date", ""), r.get("channel", "")), reverse=True)
    return _json({"items": items})


def _upsert_ad_spend(event):
    body = parse_body(event) or {}
    date = str(body.get("date") or "").strip()
    channel = str(body.get("channel") or "").strip().lower()
    amount_raw = body.get("amount")

    if not _DATE_RE.match(date):
        return error("date must be YYYY-MM-DD", 400)
    if not _CHANNEL_RE.match(channel):
        return error("channel must be 1–32 chars (letters, digits, _ or -)", 400)
    try:
        amount = Decimal(str(amount_raw))
    except (InvalidOperation, TypeError, ValueError):
        return error("amount must be a number", 400)
    if amount < 0 or amount > _MAX_AMOUNT:
        return error(f"amount must be between 0 and {_MAX_AMOUNT}", 400)

    table = get_ad_spend_table()
    table.put_item(Item={
        "date": date,
        "channel": channel,
        "amount": amount,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    })
    return _json({"date": date, "channel": channel, "amount": amount}, 201)


def _delete_ad_spend(event):
    params = event.get("pathParameters") or {}
    date = str(params.get("date") or "").strip()
    channel = str(params.get("channel") or "").strip().lower()
    if not _DATE_RE.match(date) or not _CHANNEL_RE.match(channel):
        return error("invalid date or channel", 400)
    get_ad_spend_table().delete_item(Key={"date": date, "channel": channel})
    return success({"deleted": True})


def _get_goal(event):
    params = event.get("pathParameters") or {}
    month = str(params.get("month") or "").strip()
    if not _MONTH_RE.match(month):
        return error("month must be YYYY-MM", 400)
    item = get_goals_table().get_item(Key={"month": month}).get("Item")
    if not item:
        return _json({"month": month, "profitGoal": 0})
    return _json(item)


def _set_goal(event):
    params = event.get("pathParameters") or {}
    month = str(params.get("month") or "").strip()
    if not _MONTH_RE.match(month):
        return error("month must be YYYY-MM", 400)

    body = parse_body(event) or {}
    try:
        profit_goal = Decimal(str(body.get("profitGoal")))
    except (InvalidOperation, TypeError, ValueError):
        return error("profitGoal must be a number", 400)
    if profit_goal < 0 or profit_goal > _MAX_AMOUNT:
        return error(f"profitGoal must be between 0 and {_MAX_AMOUNT}", 400)

    get_goals_table().put_item(Item={
        "month": month,
        "profitGoal": profit_goal,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    })
    return _json({"month": month, "profitGoal": profit_goal})


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    method = (event.get("requestContext", {}).get("http", {}).get("method") or "").upper()
    route_key = event.get("routeKey", "")  # e.g. "POST /admin/ad-spend"

    if method == "GET" and "/ad-spend" in route_key:
        return _list_ad_spend()
    if method == "POST" and "/ad-spend" in route_key:
        return _upsert_ad_spend(event)
    if method == "DELETE" and "/ad-spend/" in route_key:
        return _delete_ad_spend(event)
    if method == "GET" and "/goal/" in route_key:
        return _get_goal(event)
    if method == "PUT" and "/goal/" in route_key:
        return _set_goal(event)

    return error("Route not found", 404)
