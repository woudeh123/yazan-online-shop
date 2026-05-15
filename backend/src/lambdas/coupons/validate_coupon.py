"""Public endpoint: validate a coupon code against a quoted subtotal so the
checkout UI can show the discounted total before the user clicks pay.

Auth required (Cognito) — we don't want unauthenticated bots brute-forcing the
code namespace.
"""

from shared.auth import get_user_id
from shared.coupons import coupon_is_active, discount_for, fetch_coupon
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import ValidationError, optional_coupon_code


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    # Rate-limit per user so a script can't brute-force the code namespace.
    rl = enforce_default(event, bucket="coupon_validate", extra=user_id)
    if rl is not None:
        return rl

    body = parse_body(event) or {}
    try:
        code = optional_coupon_code(body.get("code"), field="code")
    except ValidationError as e:
        return error(str(e), 400)
    if not code:
        return error("Code is required")

    try:
        subtotal = float(body.get("subtotal", 0) or 0)
    except (TypeError, ValueError):
        return error("Subtotal must be a number", 400)
    if subtotal <= 0:
        return error("Subtotal must be greater than 0", 400)
    # Hard upper bound — kills overflow/abuse attempts that pass huge floats.
    if subtotal > 1_000_000:
        return error("Subtotal too large", 400)

    coupon = fetch_coupon(code)
    is_valid, reason = coupon_is_active(coupon)
    if not is_valid:
        return error(reason or "Code ungültig.", 404)

    discount = discount_for(coupon, subtotal)
    return success(
        {
            "code": code,
            "type": coupon.get("type"),
            "value": float(coupon.get("value", 0) or 0),
            "discount": float(discount),
            "subtotal": subtotal,
            "newTotal": float(max(0, subtotal - float(discount))),
        }
    )
