"""Customer support tickets — customer-facing + admin-facing in one Lambda.

Single dispatcher Lambda. Same pattern as `admin_insights.py` /
`todos.py`. Auth is enforced per-route inside the handler so we don't
need separate Lambdas (and separate log groups) for each verb.

Routes (all require a valid Cognito JWT — public ticketing is out of
scope; spam control would be a whole feature on its own):

  Customer-facing (owner-checked):
    POST   /tickets                          → create + post first message
    GET    /tickets                          → list MY tickets (newest first)
    GET    /tickets/{ticketId}               → my ticket + thread
    POST   /tickets/{ticketId}/messages      → reply to my ticket

  Admin-facing (admin-only):
    GET    /admin/tickets                    → list ALL tickets (full scan)
    GET    /admin/tickets/{ticketId}         → any ticket + thread
    POST   /admin/tickets/{ticketId}/messages → admin reply
    PATCH  /admin/tickets/{ticketId}         → update status / priority

Ticket payload shape (DynamoDB item):

    {
      "userId":        <customer-sub>,        # PK
      "ticketId":      <uuid>,                # SK + ticketId-index HASH
      "subject":       <string>,
      "category":      "general" | "payment" | "shipping" | "refund" | "product",
      "status":        "open" | "in_progress" | "waiting_customer" | "resolved" | "closed",
      "priority":      "low" | "med" | "high",
      "orderId":       <optional order ref>,
      "customerEmail": <denormalised so admin list can render without join>,
      "messages": [
        { "messageId": <uuid>,
          "role":      "customer" | "admin",
          "authorEmail": <string>,
          "body":      <string>,
          "createdAt": <iso>
        },
        ...
      ],
      "statusHistory": [
        { "status": <new>, "byRole": "customer"|"admin"|"system",
          "byEmail": <string>, "note": <optional>, "timestamp": <iso> },
        ...
      ],
      "createdAt":     <iso>,
      "updatedAt":     <iso>,
      "lastMessageAt": <iso>,
      "lastMessageBy": "customer" | "admin"
    }
"""

import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_tickets_table
from shared.response import error, parse_body, success

ALLOWED_CATEGORIES = {"general", "payment", "shipping", "refund", "product"}
ALLOWED_STATUSES = {"open", "in_progress", "waiting_customer", "resolved", "closed"}
ALLOWED_PRIORITIES = {"low", "med", "high"}

MAX_SUBJECT = 200
MAX_BODY = 10_000
MAX_TICKETS_PER_USER = 50  # cheap guardrail against runaway creates
MAX_THREAD_MESSAGES = 200  # truncate / archive past this; trivial today

ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _json(payload, status=200):
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)), status)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip(s, max_len: int) -> str:
    return str(s or "").strip()[:max_len]


def _route_key(event) -> str:
    return event.get("routeKey", "") or ""


def _method(event) -> str:
    return (event.get("requestContext", {})
            .get("http", {})
            .get("method") or "").upper()


def _find_by_ticket_id(ticket_id: str) -> dict | None:
    """Resolve a ticketId without knowing the owner by using the GSI.

    Returns None if the ticket doesn't exist. We always re-read from the
    base table (Query → get_item) so callers see a consistent view of
    `messages[]` (GSI projections are eventually consistent on writes).
    """
    if not ticket_id:
        return None
    table = get_tickets_table()
    resp = table.query(
        IndexName="ticketId-index",
        KeyConditionExpression=Key("ticketId").eq(ticket_id),
        Limit=1,
    )
    items = resp.get("Items") or []
    if not items:
        return None
    owner = items[0]["userId"]
    fresh = table.get_item(Key={"userId": owner, "ticketId": ticket_id}).get("Item")
    return fresh


# ── Customer routes ─────────────────────────────────────────────────────────

def _customer_create(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    body = parse_body(event) or {}
    subject = _strip(body.get("subject"), MAX_SUBJECT)
    message = _strip(body.get("message"), MAX_BODY)
    category = str(body.get("category") or "general").lower()
    priority = str(body.get("priority") or "med").lower()
    order_id = _strip(body.get("orderId"), 64) or None

    if not subject:
        return error("subject is required", 400)
    if not message:
        return error("message is required", 400)
    if category not in ALLOWED_CATEGORIES:
        return error(f"category must be one of: {sorted(ALLOWED_CATEGORIES)}", 400)
    if priority not in ALLOWED_PRIORITIES:
        return error(f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}", 400)
    if order_id and not ORDER_ID_RE.match(order_id):
        return error("orderId is malformed", 400)

    table = get_tickets_table()

    # Cheap per-user cap. We Query by PK so this is one read, not a scan.
    existing = table.query(
        KeyConditionExpression=Key("userId").eq(user_id),
        Select="COUNT",
    )
    if int(existing.get("Count") or 0) >= MAX_TICKETS_PER_USER:
        return error("ticket limit reached — please reply in an existing thread", 429)

    now = _now()
    ticket_id = str(uuid.uuid4())
    customer_email = get_user_email(event) or ""
    first_message = {
        "messageId": str(uuid.uuid4()),
        "role": "customer",
        "authorEmail": customer_email,
        "body": message,
        "createdAt": now,
    }

    item = {
        "userId": user_id,
        "ticketId": ticket_id,
        "subject": subject,
        "category": category,
        "status": "open",
        "priority": priority,
        "customerEmail": customer_email,
        "messages": [first_message],
        "statusHistory": [{
            "status": "open",
            "byRole": "system",
            "byEmail": customer_email,
            "note": "created",
            "timestamp": now,
        }],
        "createdAt": now,
        "updatedAt": now,
        "lastMessageAt": now,
        "lastMessageBy": "customer",
    }
    if order_id:
        item["orderId"] = order_id

    table.put_item(Item=item)
    return _json(item, 201)


def _customer_list(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    resp = get_tickets_table().query(
        KeyConditionExpression=Key("userId").eq(user_id),
    )
    items = resp.get("Items") or []
    # Newest by lastMessageAt so threads that just got an admin reply
    # bubble up — same UX as a chat inbox.
    items.sort(key=lambda r: r.get("lastMessageAt") or r.get("createdAt", ""), reverse=True)
    return _json({"items": items})


def _ticket_id_from_path(event) -> str:
    return (event.get("pathParameters") or {}).get("ticketId") or ""


def _customer_get(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)
    ticket_id = _ticket_id_from_path(event)

    item = get_tickets_table().get_item(
        Key={"userId": user_id, "ticketId": ticket_id}
    ).get("Item")
    if not item:
        return error("Ticket not found", 404)
    return _json(item)


def _customer_reply(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    ticket_id = _ticket_id_from_path(event)
    body = parse_body(event) or {}
    message = _strip(body.get("message"), MAX_BODY)
    if not message:
        return error("message is required", 400)

    return _append_message(
        owner=user_id,
        ticket_id=ticket_id,
        role="customer",
        author_email=get_user_email(event) or "",
        body_text=message,
        # A customer reply re-opens a waiting_customer ticket so the admin
        # sees it in the open queue again.
        reopen_if=("waiting_customer",),
    )


# ── Admin routes ────────────────────────────────────────────────────────────

def _admin_list(event) -> dict:
    qs = event.get("queryStringParameters") or {}
    status_filter = (qs.get("status") or "").lower().strip()
    priority_filter = (qs.get("priority") or "").lower().strip()

    # Full scan. Volume is admin-only and bounded; same trade-off as
    # `list_orders` for admin. If we ever pass ~10k tickets we'd add a
    # `byStatus` GSI here.
    resp = get_tickets_table().scan()
    items = resp.get("Items") or []

    if status_filter:
        items = [t for t in items if t.get("status") == status_filter]
    if priority_filter:
        items = [t for t in items if t.get("priority") == priority_filter]

    items.sort(key=lambda r: r.get("lastMessageAt") or r.get("createdAt", ""), reverse=True)
    return _json({"items": items})


def _admin_get(event) -> dict:
    item = _find_by_ticket_id(_ticket_id_from_path(event))
    if not item:
        return error("Ticket not found", 404)
    return _json(item)


def _admin_reply(event) -> dict:
    ticket_id = _ticket_id_from_path(event)
    existing = _find_by_ticket_id(ticket_id)
    if not existing:
        return error("Ticket not found", 404)

    body = parse_body(event) or {}
    message = _strip(body.get("message"), MAX_BODY)
    new_status = (body.get("status") or "").lower().strip() or None
    if new_status and new_status not in ALLOWED_STATUSES:
        return error(f"status must be one of: {sorted(ALLOWED_STATUSES)}", 400)
    if not message:
        return error("message is required", 400)

    return _append_message(
        owner=existing["userId"],
        ticket_id=ticket_id,
        role="admin",
        author_email=get_user_email(event) or "",
        body_text=message,
        # Admin reply default: ticket moves to waiting_customer so the
        # open-queue length reflects "needs admin action" only. Override
        # by sending `status` in the body.
        force_status=new_status or "waiting_customer",
    )


def _admin_update(event) -> dict:
    ticket_id = _ticket_id_from_path(event)
    existing = _find_by_ticket_id(ticket_id)
    if not existing:
        return error("Ticket not found", 404)

    body = parse_body(event) or {}
    new_status = (body.get("status") or "").lower().strip()
    new_priority = (body.get("priority") or "").lower().strip()
    note = _strip(body.get("note"), 500)

    if not new_status and not new_priority:
        return error("status or priority required", 400)
    if new_status and new_status not in ALLOWED_STATUSES:
        return error(f"status must be one of: {sorted(ALLOWED_STATUSES)}", 400)
    if new_priority and new_priority not in ALLOWED_PRIORITIES:
        return error(f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}", 400)

    now = _now()
    parts = ["updatedAt = :now"]
    names: dict = {}
    values: dict = {":now": now}

    if new_status:
        parts.append("#s = :status")
        names["#s"] = "status"
        values[":status"] = new_status

        entry = {
            "status": new_status,
            "byRole": "admin",
            "byEmail": get_user_email(event) or "",
            "note": note,
            "timestamp": now,
        }
        parts.append("statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)")
        values[":entry"] = [entry]
        values[":empty"] = []

    if new_priority:
        parts.append("priority = :priority")
        values[":priority"] = new_priority

    update_kwargs = {
        "Key": {"userId": existing["userId"], "ticketId": ticket_id},
        "UpdateExpression": "SET " + ", ".join(parts),
        "ExpressionAttributeValues": values,
        "ReturnValues": "ALL_NEW",
    }
    if names:
        update_kwargs["ExpressionAttributeNames"] = names

    resp = get_tickets_table().update_item(**update_kwargs)
    return _json(resp.get("Attributes") or {})


# ── Shared append helper ────────────────────────────────────────────────────

def _append_message(
    *,
    owner: str,
    ticket_id: str,
    role: str,
    author_email: str,
    body_text: str,
    reopen_if: tuple[str, ...] = (),
    force_status: str | None = None,
) -> dict:
    """Atomic message append with status-side-effects.

    `reopen_if` — re-open to `open` if the current status matches one of
    these (e.g. waiting_customer → open on customer reply).

    `force_status` — unconditionally set to this status (used by admin
    replies which default to waiting_customer).
    """
    now = _now()
    message = {
        "messageId": str(uuid.uuid4()),
        "role": role,
        "authorEmail": author_email,
        "body": body_text,
        "createdAt": now,
    }

    # First read the current row so we can decide on status transitions
    # without a second update call. There is a small race here (two
    # replies within ~ms) but at single-admin volume that's acceptable;
    # the worst case is one of two replies briefly shows the "old" status
    # before refresh.
    table = get_tickets_table()
    existing = table.get_item(Key={"userId": owner, "ticketId": ticket_id}).get("Item")
    if not existing:
        return error("Ticket not found", 404)

    if len(existing.get("messages") or []) >= MAX_THREAD_MESSAGES:
        return error("thread is full — open a new ticket", 409)

    current_status = (existing.get("status") or "").lower()
    target_status = force_status or (
        "open" if current_status in reopen_if else current_status or "open"
    )

    parts = [
        "messages = list_append(if_not_exists(messages, :empty), :msg)",
        "updatedAt = :now",
        "lastMessageAt = :now",
        "lastMessageBy = :role",
        "#s = :status",
    ]
    values = {
        ":msg": [message],
        ":empty": [],
        ":now": now,
        ":role": role,
        ":status": target_status,
    }
    names = {"#s": "status"}

    if target_status != current_status:
        history_entry = {
            "status": target_status,
            "byRole": role,
            "byEmail": author_email,
            "note": "auto-transition on reply",
            "timestamp": now,
        }
        parts.append("statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)")
        values[":entry"] = [history_entry]

    try:
        resp = table.update_item(
            Key={"userId": owner, "ticketId": ticket_id},
            UpdateExpression="SET " + ", ".join(parts),
            ExpressionAttributeValues=values,
            ExpressionAttributeNames=names,
            ConditionExpression="attribute_exists(ticketId)",
            ReturnValues="ALL_NEW",
        )
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return error("Ticket not found", 404)
        raise

    return _json(resp.get("Attributes") or {})


# ── Dispatcher ──────────────────────────────────────────────────────────────

def handler(event, context):
    method = _method(event)
    route = _route_key(event)

    # Admin routes first — they are admin-only and more specific.
    if route.startswith("GET /admin/tickets") and "{ticketId}" not in route:
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_list(event)
    if method == "GET" and "/admin/tickets/{ticketId}" in route:
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_get(event)
    if method == "POST" and "/admin/tickets/{ticketId}/messages" in route:
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_reply(event)
    if method == "PATCH" and "/admin/tickets/{ticketId}" in route:
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_update(event)

    # Customer routes — any authenticated user; per-ticket ownership is
    # enforced by the get_item key including the caller's userId.
    if method == "POST" and route.endswith("/tickets"):
        return _customer_create(event)
    if method == "GET" and route.endswith("/tickets"):
        return _customer_list(event)
    if method == "GET" and "/tickets/{ticketId}" in route:
        return _customer_get(event)
    if method == "POST" and "/tickets/{ticketId}/messages" in route:
        return _customer_reply(event)

    return error("Route not found", 404)
