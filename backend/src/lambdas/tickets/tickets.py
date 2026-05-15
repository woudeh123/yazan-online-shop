"""Customer support tickets + internal admin tickets.

Single Lambda dispatcher (same pattern as `admin_insights.py` / `todos.py`).
Auth is enforced per-route inside the handler; ownership is enforced by
the get_item key always including `userId`.

Routes (all behind the Cognito JWT authoriser):

  Customer-facing (owner-checked):
    POST   /tickets                                  → open + first message
    GET    /tickets                                  → my tickets (newest first)
    GET    /tickets/{ticketId}                       → my ticket + thread
    POST   /tickets/{ticketId}/messages              → reply
    POST   /tickets/{ticketId}/messages/upload-url   → presigned S3 POST for image
    PATCH  /tickets/{ticketId}                       → close / reopen (customer)

  Admin-facing (admin-only):
    GET    /admin/tickets                            → all tickets
    POST   /admin/tickets                            → create internal ticket
    GET    /admin/tickets/{ticketId}                 → any ticket + thread
    POST   /admin/tickets/{ticketId}/messages        → admin reply
    POST   /admin/tickets/{ticketId}/messages/upload-url → presigned S3 POST
    PATCH  /admin/tickets/{ticketId}                 → update status / priority

Ticket payload shape (DynamoDB item):

  {
    userId, ticketId,
    ticketType:    "customer_support" | "internal",   # admin-internal notes don't go to a customer
    subject,
    category:      general | payment | shipping | refund | product,
    status:        open | in_progress | waiting_customer | resolved | closed,
    priority:      low | med | high | urgent,
    orderId?,
    customerEmail,
    createdByRole: "customer" | "admin",
    messages: [
      { messageId, role: customer|admin|system, authorEmail, body,
        attachments: [imageUrl,...], createdAt }
    ],
    statusHistory: [...],
    createdAt, updatedAt,
    lastMessageAt, lastMessageBy
  }
"""

import json
import os
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_tickets_table
from shared.mail import esc, send_html
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import header_safe, sanitize_text

ALLOWED_CATEGORIES = {"general", "payment", "shipping", "refund", "product"}
ALLOWED_STATUSES = {"open", "in_progress", "waiting_customer", "resolved", "closed"}
ALLOWED_PRIORITIES = {"low", "med", "high", "urgent"}
ALLOWED_TYPES = {"customer_support", "internal"}

# (current_status, new_status) pairs the customer is allowed to set
# themselves. Admin can set any transition.
CUSTOMER_TRANSITIONS: set[tuple[str, str]] = {
    # Close from any active state.
    ("open", "closed"),
    ("in_progress", "closed"),
    ("waiting_customer", "closed"),
    # Reopen a closed or resolved ticket.
    ("closed", "open"),
    ("resolved", "open"),
}

MAX_SUBJECT = 200
MAX_BODY = 10_000
MAX_TICKETS_PER_USER = 50
MAX_THREAD_MESSAGES = 200

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_TYPES = {
    "image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif",
}
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Ticket attachments now live in a PRIVATE bucket (ATTACHMENTS_BUCKET).
# We still read PRODUCT_IMAGES_BUCKET for the (deprecated) public path so
# pre-migration messages keep rendering — see SECURITY_REPORT.md §1.
ATTACHMENTS_BUCKET = os.environ.get(
    "ATTACHMENTS_BUCKET", os.environ.get("PRODUCT_IMAGES_BUCKET", "")
)
IMAGES_BUCKET = os.environ.get("PRODUCT_IMAGES_BUCKET", "")
REGION = os.environ.get("AWS_REGION", "eu-central-1")
SELLER_EMAIL = os.environ.get("SELLER_EMAIL") or os.environ.get("SES_EMAIL_FROM", "")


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


def _safe_filename(filename: str) -> str:
    name = SAFE_NAME_RE.sub("_", filename or "").strip("._-")
    return (name or "image")[:120]


def _ticket_id_from_path(event) -> str:
    return (event.get("pathParameters") or {}).get("ticketId") or ""


def _validate_attachments(
    raw, owner_user_id: str | None = None
) -> tuple[list[str], str | None]:
    """Only image URLs in our own attachments bucket are accepted, and only
    under the caller's own `tickets/{userId}/...` prefix. This blocks two
    abuse paths at once:

      1. Remote-asset injection — UI rendering arbitrary URLs.
      2. Cross-user attachment hijack — referencing another customer's
         uploaded image just by knowing/guessing their userId.
    """
    if raw is None:
        return [], None
    if not isinstance(raw, list):
        return [], "attachments must be an array"
    if len(raw) > 10:
        return [], "too many attachments (max 10)"

    # Accept either the private attachments bucket (new) or the legacy
    # public images bucket (so old threads still render). New uploads only
    # go to ATTACHMENTS_BUCKET via _upload_url below.
    accepted_hosts: tuple[str, ...] = tuple(
        b for b in (ATTACHMENTS_BUCKET, IMAGES_BUCKET) if b
    )
    if not accepted_hosts:
        return [], "attachments bucket not configured"

    clean: list[str] = []
    for u in raw:
        s = str(u or "").strip()
        if not s:
            continue
        if len(s) > 1024:
            return [], "attachment URL too long"
        # Must start with https://<known-bucket>.s3.{region}.amazonaws.com/
        if not any(
            s.startswith(f"https://{host}.s3.") for host in accepted_hosts
        ):
            return [], "attachments must point at the project image bucket"
        # If we know who owns the message, require the key to be under their
        # own ticket prefix — `tickets/<userId>/...` — so a customer can't
        # post a URL that maps to another customer's attachment key.
        if owner_user_id:
            try:
                # Strip "https://<bucket>.s3.<region>.amazonaws.com/" then
                # check the path prefix.
                path = s.split(".amazonaws.com/", 1)[1] if ".amazonaws.com/" in s else ""
            except IndexError:
                path = ""
            if not path.startswith(f"tickets/{owner_user_id}/"):
                return [], "attachment must live under your own ticket folder"
        clean.append(s)
    return clean, None


def _find_by_ticket_id(ticket_id: str) -> dict | None:
    """Resolve a ticketId without knowing the owner via the GSI, then
    re-read from the base table so the caller sees a consistent thread."""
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
    return table.get_item(
        Key={"userId": items[0]["userId"], "ticketId": ticket_id}
    ).get("Item")


# ── Email side-effects (best-effort, never fail the request) ────────────────

def _safe_send(to_email: str, subject: str, body_html: str) -> None:
    """SES failures must not break the API call. We log and move on; the
    ticket data is already persisted, so the message is the audit trail."""
    if not to_email:
        return
    try:
        send_html(to_email, subject, body_html)
    except Exception as exc:  # pragma: no cover — SES path
        print(f"[tickets] mail send failed: {exc}")


def _notify_admin_of_new_ticket(item: dict) -> None:
    body = (
        "<h2>Neues Support-Ticket</h2>"
        f"<p><strong>Betreff:</strong> {esc(item.get('subject'))}<br>"
        f"<strong>Kunde:</strong> {esc(item.get('customerEmail'))}<br>"
        f"<strong>Kategorie:</strong> {esc(item.get('category'))} · "
        f"<strong>Priorität:</strong> {esc(item.get('priority'))}</p>"
        f"<p style='white-space:pre-wrap'>{esc(item.get('messages', [{}])[0].get('body', ''))}</p>"
        f"<p><a href='https://shop.oudehonline.com/admin/tickets'>Im Admin-Dashboard öffnen</a></p>"
    )
    _safe_send(SELLER_EMAIL, f"[Support] {item.get('subject')}", body)


def _notify_customer_of_admin_reply(ticket: dict, msg_body: str) -> None:
    if ticket.get("ticketType") == "internal":
        return  # Internal admin tickets never email anyone.
    customer = ticket.get("customerEmail")
    if not customer:
        return
    body = (
        f"<p>Hallo,</p>"
        f"<p>du hast eine Antwort auf dein Ticket <strong>{esc(ticket.get('subject'))}</strong> erhalten:</p>"
        f"<blockquote style='border-left:3px solid #ddd;padding:0 12px;color:#444;white-space:pre-wrap'>"
        f"{esc(msg_body)}</blockquote>"
        f"<p><a href='https://shop.oudehonline.com/support'>Antwort anzeigen</a></p>"
    )
    _safe_send(customer, f"Antwort: {ticket.get('subject')}", body)


def _notify_customer_of_status_change(ticket: dict, new_status: str) -> None:
    if ticket.get("ticketType") == "internal":
        return
    customer = ticket.get("customerEmail")
    if not customer:
        return
    body = (
        f"<p>Hallo,</p>"
        f"<p>der Status deines Tickets <strong>{esc(ticket.get('subject'))}</strong> "
        f"ist jetzt: <strong>{esc(new_status)}</strong>.</p>"
        f"<p><a href='https://shop.oudehonline.com/support'>Ticket öffnen</a></p>"
    )
    _safe_send(customer, f"Status: {ticket.get('subject')}", body)


# ── Customer routes ─────────────────────────────────────────────────────────

def _customer_create(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    # Throttle ticket creation to keep one user from spamming the seller inbox.
    rl = enforce_default(event, bucket="ticket_create", extra=user_id)
    if rl is not None:
        return rl

    body = parse_body(event) or {}
    # Subject becomes an SES Subject — scrub CR/LF so a hostile customer
    # can't smuggle additional headers when we email the seller.
    subject = header_safe(body.get("subject"), max_len=MAX_SUBJECT)
    message = sanitize_text(body.get("message"), max_len=MAX_BODY)
    category = str(body.get("category") or "general").lower()
    priority = str(body.get("priority") or "med").lower()
    order_id = _strip(body.get("orderId"), 64) or None
    attachments, err = _validate_attachments(
        body.get("attachments"), owner_user_id=user_id
    )
    if err:
        return error(err, 400)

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
    existing = table.query(
        KeyConditionExpression=Key("userId").eq(user_id),
        Select="COUNT",
    )
    if int(existing.get("Count") or 0) >= MAX_TICKETS_PER_USER:
        return error("ticket limit reached — reply in an existing thread", 429)

    now = _now()
    ticket_id = str(uuid.uuid4())
    customer_email = get_user_email(event) or ""

    item = {
        "userId": user_id,
        "ticketId": ticket_id,
        "ticketType": "customer_support",
        "createdByRole": "customer",
        "subject": subject,
        "category": category,
        "status": "open",
        "priority": priority,
        "customerEmail": customer_email,
        "messages": [{
            "messageId": str(uuid.uuid4()),
            "role": "customer",
            "authorEmail": customer_email,
            "body": message,
            "attachments": attachments,
            "createdAt": now,
        }],
        "statusHistory": [{
            "status": "open", "byRole": "system", "byEmail": customer_email,
            "note": "created", "timestamp": now,
        }],
        "createdAt": now, "updatedAt": now,
        "lastMessageAt": now, "lastMessageBy": "customer",
    }
    if order_id:
        item["orderId"] = order_id

    table.put_item(Item=item)
    print(
        f"[tickets] customer_create user={user_id} ticket={ticket_id} "
        f"type=customer_support email={customer_email}"
    )
    _notify_admin_of_new_ticket(item)
    return _json(item, 201)


def _customer_list(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)
    resp = get_tickets_table().query(
        KeyConditionExpression=Key("userId").eq(user_id),
    )
    items = [t for t in (resp.get("Items") or []) if t.get("ticketType") != "internal"]
    items.sort(key=lambda r: r.get("lastMessageAt") or r.get("createdAt", ""), reverse=True)
    return _json({"items": items})


def _customer_get(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)
    item = get_tickets_table().get_item(
        Key={"userId": user_id, "ticketId": _ticket_id_from_path(event)}
    ).get("Item")
    if not item or item.get("ticketType") == "internal":
        return error("Ticket not found", 404)
    return _json(item)


def _customer_reply(event) -> dict:
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    ticket_id = _ticket_id_from_path(event)

    rl = enforce_default(event, bucket="ticket_reply", extra=user_id)
    if rl is not None:
        return rl

    body = parse_body(event) or {}
    message = sanitize_text(body.get("message"), max_len=MAX_BODY)
    attachments, err = _validate_attachments(
        body.get("attachments"), owner_user_id=user_id
    )
    if err:
        return error(err, 400)
    if not message and not attachments:
        return error("message or attachments required", 400)

    return _append_message(
        owner=user_id,
        ticket_id=ticket_id,
        role="customer",
        author_email=get_user_email(event) or "",
        body_text=message,
        attachments=attachments,
        # Customer reply on a waiting_customer ticket bounces it back to open
        # so the admin queue surfaces it. Resolved / closed get re-opened too.
        reopen_if=("waiting_customer", "resolved", "closed"),
        customer_facing_only=True,
    )


def _customer_update(event) -> dict:
    """Customer can close or reopen their own ticket — that's it."""
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)
    ticket_id = _ticket_id_from_path(event)

    existing = get_tickets_table().get_item(
        Key={"userId": user_id, "ticketId": ticket_id}
    ).get("Item")
    if not existing or existing.get("ticketType") == "internal":
        return error("Ticket not found", 404)

    body = parse_body(event) or {}
    new_status = (body.get("status") or "").lower().strip()
    if new_status not in {"closed", "open"}:
        return error("customer can only set status to closed or open", 400)

    return _apply_status_change(
        owner=user_id, ticket_id=ticket_id, existing=existing,
        new_status=new_status, new_priority=None,
        by_role="customer", by_email=get_user_email(event) or "",
        note="closed by customer" if new_status == "closed" else "reopened by customer",
        notify_customer=False,
    )


# ── Admin routes ────────────────────────────────────────────────────────────

def _admin_list(event) -> dict:
    qs = event.get("queryStringParameters") or {}
    status_filter = (qs.get("status") or "").lower().strip()
    priority_filter = (qs.get("priority") or "").lower().strip()
    type_filter = (qs.get("type") or "").lower().strip()  # customer_support | internal | (empty=both)

    resp = get_tickets_table().scan()
    items = resp.get("Items") or []
    raw_count = len(items)

    if type_filter in ALLOWED_TYPES:
        # `or "customer_support"` (not `.get(..., default)`) so a ticket
        # whose ticketType is missing OR empty/None — e.g. pre-redesign
        # rows — still counts as a customer-support ticket.
        items = [
            t for t in items
            if (t.get("ticketType") or "customer_support") == type_filter
        ]
    if status_filter:
        items = [t for t in items if t.get("status") == status_filter]
    if priority_filter:
        items = [t for t in items if t.get("priority") == priority_filter]

    items.sort(key=lambda r: r.get("lastMessageAt") or r.get("createdAt", ""), reverse=True)
    print(
        f"[tickets] admin_list type={type_filter or '*'} status={status_filter or '*'} "
        f"scan={raw_count} -> returned={len(items)}"
    )
    return _json({"items": items})


def _admin_create(event) -> dict:
    """Create an internal ticket OR a ticket on behalf of a customer.

    Body:
      - ticketType:    customer_support | internal (default internal here)
      - subject, message — required
      - category, priority — optional
      - onBehalfOfUserId — required iff ticketType == customer_support
      - customerEmail   — required iff ticketType == customer_support
      - orderId         — optional
    """
    body = parse_body(event) or {}
    ticket_type = str(body.get("ticketType") or "internal").lower()
    if ticket_type not in ALLOWED_TYPES:
        return error(f"ticketType must be one of: {sorted(ALLOWED_TYPES)}", 400)

    subject = _strip(body.get("subject"), MAX_SUBJECT)
    message = _strip(body.get("message"), MAX_BODY)
    category = str(body.get("category") or "general").lower()
    priority = str(body.get("priority") or "med").lower()
    attachments, err = _validate_attachments(body.get("attachments"))
    if err:
        return error(err, 400)

    if not subject or not message:
        return error("subject and message are required", 400)
    if category not in ALLOWED_CATEGORIES:
        return error(f"category must be one of: {sorted(ALLOWED_CATEGORIES)}", 400)
    if priority not in ALLOWED_PRIORITIES:
        return error(f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}", 400)

    if ticket_type == "internal":
        # Internal tickets live under the admin's own userId so they never
        # surface to a customer's `GET /tickets`.
        owner = get_user_id(event) or ""
        customer_email = ""
    else:
        owner = _strip(body.get("onBehalfOfUserId"), 64)
        customer_email = _strip(body.get("customerEmail"), 200)
        if not owner or not customer_email:
            return error("onBehalfOfUserId and customerEmail required for customer_support", 400)

    now = _now()
    item = {
        "userId": owner,
        "ticketId": str(uuid.uuid4()),
        "ticketType": ticket_type,
        "createdByRole": "admin",
        "subject": subject,
        "category": category,
        "status": "open",
        "priority": priority,
        "customerEmail": customer_email,
        "messages": [{
            "messageId": str(uuid.uuid4()),
            "role": "admin",
            "authorEmail": get_user_email(event) or "",
            "body": message,
            "attachments": attachments,
            "createdAt": now,
        }],
        "statusHistory": [{
            "status": "open", "byRole": "admin",
            "byEmail": get_user_email(event) or "",
            "note": "created by admin", "timestamp": now,
        }],
        "createdAt": now, "updatedAt": now,
        "lastMessageAt": now, "lastMessageBy": "admin",
    }
    order_id = _strip(body.get("orderId"), 64) or None
    if order_id:
        item["orderId"] = order_id

    get_tickets_table().put_item(Item=item)
    # Customer-support ticket on their behalf → notify them so they don't
    # miss it. Internal tickets stay silent.
    if ticket_type == "customer_support":
        _notify_customer_of_admin_reply(item, message)
    return _json(item, 201)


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
    attachments, err = _validate_attachments(body.get("attachments"))
    if err:
        return error(err, 400)
    new_status = (body.get("status") or "").lower().strip() or None
    if new_status and new_status not in ALLOWED_STATUSES:
        return error(f"status must be one of: {sorted(ALLOWED_STATUSES)}", 400)
    if not message and not attachments:
        return error("message or attachments required", 400)

    # Default transition: customer-support → waiting_customer; internal stays as-is.
    is_customer_facing = existing.get("ticketType", "customer_support") == "customer_support"
    target_status = new_status or ("waiting_customer" if is_customer_facing else None)

    result = _append_message(
        owner=existing["userId"],
        ticket_id=ticket_id,
        role="admin",
        author_email=get_user_email(event) or "",
        body_text=message,
        attachments=attachments,
        force_status=target_status,
        customer_facing_only=False,
    )
    # The Lambda returns a JSON response dict; only notify on success.
    if is_customer_facing and result.get("statusCode") == 200 and message:
        # Re-read the fresh ticket so we email the right metadata.
        fresh = _find_by_ticket_id(ticket_id)
        if fresh:
            _notify_customer_of_admin_reply(fresh, message)
    return result


def _admin_update(event) -> dict:
    ticket_id = _ticket_id_from_path(event)
    existing = _find_by_ticket_id(ticket_id)
    if not existing:
        return error("Ticket not found", 404)

    body = parse_body(event) or {}
    new_status = (body.get("status") or "").lower().strip() or None
    new_priority = (body.get("priority") or "").lower().strip() or None
    note = _strip(body.get("note"), 500)

    if not new_status and not new_priority:
        return error("status or priority required", 400)
    if new_status and new_status not in ALLOWED_STATUSES:
        return error(f"status must be one of: {sorted(ALLOWED_STATUSES)}", 400)
    if new_priority and new_priority not in ALLOWED_PRIORITIES:
        return error(f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}", 400)

    return _apply_status_change(
        owner=existing["userId"], ticket_id=ticket_id, existing=existing,
        new_status=new_status, new_priority=new_priority,
        by_role="admin", by_email=get_user_email(event) or "",
        note=note or "admin update",
        notify_customer=True,
    )


# ── Shared append helpers ───────────────────────────────────────────────────

def _append_message(
    *,
    owner: str,
    ticket_id: str,
    role: str,
    author_email: str,
    body_text: str,
    attachments: list[str] | None = None,
    reopen_if: tuple[str, ...] = (),
    force_status: str | None = None,
    customer_facing_only: bool = False,
) -> dict:
    now = _now()
    table = get_tickets_table()
    existing = table.get_item(Key={"userId": owner, "ticketId": ticket_id}).get("Item")
    if not existing:
        return error("Ticket not found", 404)
    if customer_facing_only and existing.get("ticketType") == "internal":
        return error("Ticket not found", 404)
    if len(existing.get("messages") or []) >= MAX_THREAD_MESSAGES:
        return error("thread is full — open a new ticket", 409)

    message = {
        "messageId": str(uuid.uuid4()),
        "role": role,
        "authorEmail": author_email,
        "body": body_text or "",
        "attachments": attachments or [],
        "createdAt": now,
    }

    current_status = (existing.get("status") or "").lower()
    target_status = force_status or (
        "open" if current_status in reopen_if else current_status or "open"
    )

    new_messages = list(existing.get("messages") or []) + [message]
    # Inject a centered "system" event whenever status changes so the chat
    # view can render it inline. The canonical history lives in
    # statusHistory[], but the UI gets the better UX from this inline rail.
    if target_status != current_status:
        new_messages.append({
            "messageId": str(uuid.uuid4()),
            "role": "system",
            "authorEmail": "",
            "body": f"Status: {target_status}",
            "attachments": [],
            "createdAt": now,
        })

    parts = [
        "messages = :msgs",
        "updatedAt = :now",
        "lastMessageAt = :now",
        "lastMessageBy = :role",
        "#s = :status",
    ]
    values = {
        ":msgs": new_messages,
        ":now": now,
        ":role": role,
        ":status": target_status,
    }
    names = {"#s": "status"}

    if target_status != current_status:
        history_entry = {
            "status": target_status, "byRole": role,
            "byEmail": author_email, "note": "auto-transition on reply",
            "timestamp": now,
        }
        parts.append("statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)")
        values[":entry"] = [history_entry]
        values[":empty"] = []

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


def _apply_status_change(
    *,
    owner: str,
    ticket_id: str,
    existing: dict,
    new_status: str | None,
    new_priority: str | None,
    by_role: str,
    by_email: str,
    note: str,
    notify_customer: bool,
) -> dict:
    """Single source of truth for status / priority writes from both
    `customer_update` and `admin_update`."""
    now = _now()
    current_status = (existing.get("status") or "").lower()

    # Customer permission gate — only the explicit (current → new) pairs in
    # CUSTOMER_TRANSITIONS are allowed. Admin can make any transition.
    if by_role == "customer" and new_status and new_status != current_status:
        if (current_status, new_status) not in CUSTOMER_TRANSITIONS:
            return error("status transition not allowed", 403)

    parts = ["updatedAt = :now"]
    names: dict = {}
    values: dict = {":now": now}

    status_changed = bool(new_status and new_status != current_status)
    if status_changed:
        parts.append("#s = :status")
        names["#s"] = "status"
        values[":status"] = new_status

        history_entry = {
            "status": new_status, "byRole": by_role,
            "byEmail": by_email, "note": note, "timestamp": now,
        }
        parts.append("statusHistory = list_append(if_not_exists(statusHistory, :empty), :entry)")
        values[":entry"] = [history_entry]
        values[":empty"] = []

        # Inline system message for the chat UI.
        new_messages = list(existing.get("messages") or []) + [{
            "messageId": str(uuid.uuid4()),
            "role": "system", "authorEmail": "",
            "body": f"Status: {new_status}",
            "attachments": [],
            "createdAt": now,
        }]
        parts.append("messages = :msgs")
        values[":msgs"] = new_messages
        parts.append("lastMessageAt = :now")
        parts.append("lastMessageBy = :role")
        values[":role"] = "system"

    if new_priority and new_priority != existing.get("priority"):
        parts.append("priority = :priority")
        values[":priority"] = new_priority

    update_kwargs = {
        "Key": {"userId": owner, "ticketId": ticket_id},
        "UpdateExpression": "SET " + ", ".join(parts),
        "ExpressionAttributeValues": values,
        "ReturnValues": "ALL_NEW",
    }
    if names:
        update_kwargs["ExpressionAttributeNames"] = names

    resp = get_tickets_table().update_item(**update_kwargs)
    updated = resp.get("Attributes") or {}

    if status_changed and notify_customer:
        _notify_customer_of_status_change(updated, new_status or "")

    return _json(updated)


# ── Upload-URL handler ──────────────────────────────────────────────────────

def _upload_url(event) -> dict:
    """Pre-signed S3 POST for an attachment image, into the PRIVATE
    attachments bucket. Owner-check is implicit via the JWT — the key
    prefix `tickets/{userId}/...` means two users can't write to each
    other's spaces, and `_validate_attachments` later enforces the same
    prefix when the URL is re-submitted in a ticket reply.

    The returned `imageUrl` points at the private bucket; consumers fetch
    it through a separate presigned-GET endpoint, never directly. We
    return the bucket URL purely so the message metadata round-trips.
    """
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    # Cap the number of presigned-POST URLs one caller can mint per hour.
    rl = enforce_default(event, bucket="support_upload", extra=user_id)
    if rl is not None:
        return rl

    if not ATTACHMENTS_BUCKET:
        return error("Attachments bucket not configured", 500)

    body = parse_body(event) or {}
    filename = str(body.get("filename") or "").strip()
    content_type = str(body.get("contentType") or "").strip().lower()
    if not filename or len(filename) > 200:
        return error("filename is required", 400)
    if content_type not in ALLOWED_ATTACHMENT_TYPES:
        return error(
            "contentType must be one of: "
            + ", ".join(sorted(ALLOWED_ATTACHMENT_TYPES)),
            400,
        )

    key = f"tickets/{user_id}/{uuid.uuid4()}/{_safe_filename(filename)}"
    s3 = boto3.client("s3", region_name=REGION)
    try:
        post = s3.generate_presigned_post(
            Bucket=ATTACHMENTS_BUCKET,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, MAX_ATTACHMENT_BYTES],
            ],
            ExpiresIn=300,
        )
    except ClientError as e:
        print(f"tickets upload-url presign failed: {e}")
        return error("Failed to generate upload URL", 500)

    return success({
        "uploadUrl": post["url"],
        "fields": post["fields"],
        "imageUrl": (
            f"https://{ATTACHMENTS_BUCKET}.s3.{REGION}.amazonaws.com/{key}"
        ),
        "maxBytes": MAX_ATTACHMENT_BYTES,
    })


# ── Presigned-GET for private attachments ──────────────────────────────────

def _attachment_download_url(event) -> dict:
    """Return a short-lived presigned GET URL for a ticket attachment that
    lives in the PRIVATE attachments bucket.

    Authorization:
      - admin: can fetch any `tickets/...` key
      - customer: only `tickets/{caller_userId}/...`

    The frontend will swap the raw `imageUrl` for the result of this call
    when it goes to render the thumbnail. Old public-bucket URLs (legacy
    attachments) keep rendering directly — see SECURITY_REPORT.md §1.
    """
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    if not ATTACHMENTS_BUCKET:
        return error("Attachments bucket not configured", 500)

    qs = event.get("queryStringParameters") or {}
    key = (qs.get("key") or "").strip()
    if not key or len(key) > 512:
        return error("key is required", 400)
    if ".." in key or key.startswith("/"):
        return error("key is invalid", 400)
    if not key.startswith("tickets/"):
        return error("key must point at a ticket attachment", 400)

    if not is_admin(event):
        if not key.startswith(f"tickets/{user_id}/"):
            return error("Forbidden", 403)

    s3 = boto3.client("s3", region_name=REGION)
    try:
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": ATTACHMENTS_BUCKET, "Key": key},
            ExpiresIn=300,
        )
    except ClientError as e:
        print(f"[tickets] attachment-download presign failed: {e}")
        return error("Failed to generate download URL", 500)
    return success({"url": url, "expiresIn": 300})


# ── Dispatcher ──────────────────────────────────────────────────────────────

def handler(event, context):
    method = _method(event)
    route = _route_key(event)

    # ── Attachment download (auth + ownership inside the handler) ──
    if route in ("GET /tickets/attachment-url", "GET /admin/tickets/attachment-url"):
        if route.startswith("GET /admin") and not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _attachment_download_url(event)

    # ── Admin (admin-only) ──
    if route == "GET /admin/tickets":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_list(event)
    if route == "POST /admin/tickets":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_create(event)
    if route == "GET /admin/tickets/{ticketId}":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_get(event)
    if route == "POST /admin/tickets/{ticketId}/messages":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_reply(event)
    if route == "POST /admin/tickets/{ticketId}/messages/upload-url":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _upload_url(event)
    if route == "PATCH /admin/tickets/{ticketId}":
        if not is_admin(event):
            return error("Forbidden — admin access required", 403)
        return _admin_update(event)

    # ── Customer (authenticated NON-admin users only) ──
    # Architectural rule: customers ask for support; admins manage support
    # via /admin/tickets. An admin must never act through the customer
    # portal — no "admin opening tickets against himself". We reject at the
    # API edge too, not just in the SPA, so a hand-crafted request can't
    # bypass the frontend route guard.
    customer_routes = {
        "POST /tickets": _customer_create,
        "GET /tickets": _customer_list,
        "GET /tickets/{ticketId}": _customer_get,
        "POST /tickets/{ticketId}/messages": _customer_reply,
        "POST /tickets/{ticketId}/messages/upload-url": _upload_url,
        "PATCH /tickets/{ticketId}": _customer_update,
    }
    handler_fn = customer_routes.get(route)
    if handler_fn is not None:
        if is_admin(event):
            return error(
                "Admins manage tickets via the admin dashboard, "
                "not the customer support portal.",
                403,
            )
        return handler_fn(event)

    return error(f"Route not found: {method} {route}", 404)
