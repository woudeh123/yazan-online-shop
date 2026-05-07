"""Shared coupon helpers — used by validate_coupon and create_order so the
discount logic stays in one place and the price the customer sees in checkout
is the exact same the order is charged for."""

import os
from datetime import datetime, timezone
from decimal import Decimal

from shared.dynamodb import get_dynamodb

COUPONS_TABLE = os.environ.get("COUPONS_TABLE", "")


def normalize_code(raw: str | None) -> str:
    return (raw or "").strip().upper()[:32]


def fetch_coupon(code: str) -> dict | None:
    if not code or not COUPONS_TABLE:
        return None
    table = get_dynamodb().Table(COUPONS_TABLE)
    return table.get_item(Key={"code": code}).get("Item")


def coupon_is_active(coupon: dict | None) -> tuple[bool, str | None]:
    """(is_valid, reason_if_not). reason_if_not goes back to the customer."""
    if not coupon:
        return False, "Code nicht gefunden."

    expires_at = coupon.get("expiresAt")
    if expires_at:
        try:
            exp = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp:
                return False, "Code ist abgelaufen."
        except (ValueError, TypeError):
            pass  # malformed dates → treat as unbounded rather than crash

    max_uses = coupon.get("maxUses")
    used = int(coupon.get("usedCount", 0) or 0)
    if max_uses is not None and used >= int(max_uses):
        return False, "Code wurde bereits zu oft eingelöst."

    return True, None


def discount_for(coupon: dict, subtotal) -> Decimal:
    """Compute the absolute discount in EUR for the given subtotal. Caps at the
    subtotal so the order can never go negative even with a bogus coupon."""
    sub = Decimal(str(subtotal))
    ctype = (coupon.get("type") or "").lower()
    value = Decimal(str(coupon.get("value", 0) or 0))
    if ctype == "percent":
        d = (sub * value / Decimal("100")).quantize(Decimal("0.01"))
    elif ctype == "fixed":
        d = value
    else:
        d = Decimal("0")
    if d < 0:
        d = Decimal("0")
    if d > sub:
        d = sub
    return d


def increment_usage(code: str) -> None:
    """Best-effort usage counter — non-atomic on purpose, since coupon math is
    soft (admin can always reset). Caller catches exceptions."""
    if not code or not COUPONS_TABLE:
        return
    table = get_dynamodb().Table(COUPONS_TABLE)
    table.update_item(
        Key={"code": code},
        UpdateExpression="ADD usedCount :one SET lastUsedAt = :now",
        ExpressionAttributeValues={
            ":one": 1,
            ":now": datetime.now(timezone.utc).isoformat(),
        },
    )
