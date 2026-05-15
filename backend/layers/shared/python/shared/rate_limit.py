"""Distributed-safe rate limiter — DynamoDB fixed-window counter.

One row per (key, window-start). DynamoDB `UpdateItem ADD` increments the
counter atomically, so two concurrent Lambdas counting the same key cannot
race past the limit. Rows carry a TTL (`expiresAt`) so the table self-cleans
without us having to scan / delete.

Used for:
  - auth/guest-session, newsletter, paypal-create  → per IP + email
  - coupons/validate, reviews, feedback, tickets   → per user
  - login (frontend hits Cognito directly so we can't gate it here, but the
    Cognito UserPool has its own throttling)

Usage:

    from shared.rate_limit import check, client_ip

    allowed, retry_after = check(
        key=f"guest:{client_ip(event)}:{email}",
        max_count=5,
        window_seconds=15 * 60,
    )
    if not allowed:
        return rate_limited(retry_after)
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Tuple

import boto3
from botocore.exceptions import ClientError

from shared.response import error

_RATE_LIMIT_TABLE_NAME = os.environ.get("RATE_LIMIT_TABLE", "")
_table = None
_DISABLED = False


def _get_table():
    global _table, _DISABLED
    if _DISABLED:
        return None
    if _table is None:
        if not _RATE_LIMIT_TABLE_NAME:
            # Without a table we fail open (log only). The deployment must wire
            # RATE_LIMIT_TABLE on every Lambda using the limiter; missing wiring
            # is a config bug, not a reason to refuse traffic.
            print("[rate_limit] RATE_LIMIT_TABLE not set — limiter disabled")
            _DISABLED = True
            return None
        _table = boto3.resource("dynamodb").Table(_RATE_LIMIT_TABLE_NAME)
    return _table


def client_ip(event: dict) -> str:
    """Best-effort source IP. HTTP API v2 events expose it at
    `requestContext.http.sourceIp`. Returns `unknown` if absent so we never
    rate-limit by an empty key (which would be every caller)."""
    try:
        ip = (
            event.get("requestContext", {})
            .get("http", {})
            .get("sourceIp")
        )
    except (AttributeError, KeyError):
        ip = None
    return (ip or "unknown").strip()[:64]


def _hash_key(key: str) -> str:
    """Compact, opaque key — avoids logging raw emails/IPs as DDB partition
    keys. Lookups are still O(1)."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


def check(
    *,
    key: str,
    max_count: int,
    window_seconds: int,
) -> Tuple[bool, int]:
    """Return (allowed, retry_after_seconds).

    `allowed=True` means the caller can proceed. `retry_after_seconds` is the
    seconds until the current window resets (0 when allowed).

    Fail-open: if DynamoDB errors out we let the request through and log. The
    limiter is defense-in-depth, never the only line.
    """
    table = _get_table()
    if table is None:
        return True, 0

    now = int(time.time())
    window_start = now - (now % window_seconds)
    pk = f"{_hash_key(key)}:{window_start}"
    ttl = window_start + window_seconds + 60  # +60s grace for clock skew

    try:
        resp = table.update_item(
            Key={"pk": pk},
            UpdateExpression="ADD #c :one SET expiresAt = if_not_exists(expiresAt, :ttl)",
            ExpressionAttributeNames={"#c": "count"},
            ExpressionAttributeValues={":one": 1, ":ttl": ttl},
            ReturnValues="ALL_NEW",
        )
    except ClientError as e:
        print(f"[rate_limit] update_item failed: {e}; failing open")
        return True, 0

    count = int(resp.get("Attributes", {}).get("count", 1))
    if count > max_count:
        return False, max(1, (window_start + window_seconds) - now)
    return True, 0


def rate_limited(retry_after: int, message: str = "Too many requests") -> dict:
    """Build a uniform 429 response with Retry-After (RFC 6585 / 7231)."""
    return {
        "statusCode": 429,
        "headers": {
            "Content-Type": "application/json",
            "Retry-After": str(max(1, int(retry_after))),
        },
        "body": '{"error": "%s", "retryAfter": %d}' % (message, max(1, int(retry_after))),
    }


def enforce(
    event: dict,
    *,
    bucket: str,
    max_count: int,
    window_seconds: int,
    extra: str = "",
) -> dict | None:
    """Convenience wrapper: rate-limit by client IP + optional extra key
    (e.g. an email). Returns `None` when allowed, or a ready-to-return 429
    response dict when the limit is exceeded.

    Bucket disambiguates limiters that share the same IP, e.g. you want a
    separate counter for `guest-session` vs `paypal-create`.
    """
    ip = client_ip(event)
    composite = f"{bucket}:{ip}"
    if extra:
        composite += ":" + extra.strip().lower()[:120]

    allowed, retry_after = check(
        key=composite,
        max_count=max_count,
        window_seconds=window_seconds,
    )
    if not allowed:
        print(f"[rate_limit] BLOCKED bucket={bucket} ip={ip} extra={extra[:32]}")
        return rate_limited(retry_after)
    return None


# Sensible per-bucket defaults so callers don't all hand-roll their own.
# Tweak in one place; every lambda picks up the change next deploy.
LIMITS = {
    # 5 attempts / 15 min — matches the spec for auth endpoints.
    "auth": (5, 15 * 60),
    "newsletter": (5, 15 * 60),
    "paypal_create": (10, 5 * 60),
    "coupon_validate": (20, 5 * 60),
    "review_submit": (3, 60 * 60),
    "feedback_submit": (5, 60 * 60),
    "ticket_create": (5, 60 * 60),
    "ticket_reply": (30, 60 * 60),
    "support_upload": (20, 60 * 60),
}


def enforce_default(event: dict, bucket: str, extra: str = "") -> dict | None:
    """Like `enforce` but reads (max_count, window_seconds) from LIMITS."""
    max_count, window_seconds = LIMITS.get(bucket, (60, 60))
    return enforce(
        event,
        bucket=bucket,
        max_count=max_count,
        window_seconds=window_seconds,
        extra=extra,
    )


__all__ = [
    "LIMITS",
    "check",
    "client_ip",
    "enforce",
    "enforce_default",
    "rate_limited",
]
