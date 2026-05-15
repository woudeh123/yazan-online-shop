"""Public endpoint: newsletter signup → grants a single-use €10 coupon and
mails it to the subscriber. Auth: NONE (anyone can sign up).

Idempotency: re-subscribing with the same email re-sends the existing coupon
instead of creating a new one — so a refresh-happy customer can't farm codes.
"""

import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.dynamodb import get_dynamodb
from shared.mail import esc, send_html
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success

SUBSCRIBERS_TABLE = os.environ["NEWSLETTER_TABLE"]
COUPONS_TABLE = os.environ["COUPONS_TABLE"]
WELCOME_DISCOUNT_EUR = 5
COUPON_VALIDITY_DAYS = 60

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _generate_code() -> str:
    """8-char human-readable code (no ambiguous chars)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
    return "WELCOME-" + "".join(secrets.choice(alphabet) for _ in range(6))


def _welcome_mail_html(code: str, expires_at: str) -> str:
    return (
        "<h2>Willkommen bei OUDEH 👋</h2>"
        f"<p>Schön, dass du dabei bist! Hier ist dein <strong>€{WELCOME_DISCOUNT_EUR} Willkommens-Gutschein</strong>:</p>"
        f"<p style='font-size:1.4rem;letter-spacing:2px;font-weight:700;"
        f"background:#fff7d6;border:1px dashed #f5b301;padding:14px 20px;"
        f"border-radius:8px;text-align:center'>{esc(code)}</p>"
        f"<p style='font-size:0.85rem;color:#666'>Gültig bis {esc(expires_at[:10])}, "
        "einlösbar im Checkout. Eine Einlösung pro Gutschein.</p>"
        "<p>Wir melden uns gelegentlich mit Neuheiten und Aktionen. "
        "Du kannst dich jederzeit wieder abmelden.</p>"
    )


def handler(event, context):
    body = parse_body(event) or {}
    email = str(body.get("email") or "").strip().lower()
    if not email or not EMAIL_RE.match(email) or len(email) > 200:
        return error("Bitte gültige E-Mail eingeben.", 400)

    # Public endpoint → bot magnet. Throttle per IP AND per address so a
    # single bot can't churn coupons for thousands of addresses.
    rl = enforce_default(event, bucket="newsletter")
    if rl is not None:
        return rl
    rl = enforce_default(event, bucket="newsletter", extra=email)
    if rl is not None:
        return rl

    subs_table = get_dynamodb().Table(SUBSCRIBERS_TABLE)
    coupons_table = get_dynamodb().Table(COUPONS_TABLE)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=COUPON_VALIDITY_DAYS)).isoformat()

    existing = subs_table.get_item(Key={"email": email}).get("Item")
    if existing and existing.get("welcomeCode"):
        # Re-send the existing code instead of issuing a new one
        code = existing["welcomeCode"]
        try:
            send_html(email, "Dein OUDEH Willkommens-Gutschein",
                      _welcome_mail_html(code, expires_at))
        except Exception as e:
            print(f"newsletter resend mail failed for {email}: {e}")
        return success({"message": "Code erneut gesendet.", "resend": True})

    # First-time subscriber: mint a code that's tied to this email
    code = _generate_code()
    coupons_table.put_item(
        Item={
            "code": code,
            "type": "fixed",
            "value": Decimal(str(WELCOME_DISCOUNT_EUR)),
            "createdAt": now.isoformat(),
            "expiresAt": expires_at,
            "maxUses": 1,
            "usedCount": 0,
            "source": "newsletter",
            "issuedTo": email,
        },
        # If the unlikely happens (UUID collision) we want a clean error,
        # not a silent overwrite.
        ConditionExpression="attribute_not_exists(code)",
    )
    subs_table.put_item(
        Item={
            "email": email,
            "subscribedAt": now.isoformat(),
            "welcomeCode": code,
            "active": True,
        }
    )

    try:
        send_html(email, "Dein OUDEH Willkommens-Gutschein",
                  _welcome_mail_html(code, expires_at))
    except Exception as e:
        # Subscription is already saved; mail failure is logged but not fatal.
        # The user can still unsubscribe / resubscribe to re-trigger the mail.
        print(f"newsletter welcome mail failed for {email}: {e}")
        return success({"message": "Anmeldung gespeichert, Mail-Versand verzögert."})

    return success({"message": "Willkommensgutschein per E-Mail gesendet."}, 201)
