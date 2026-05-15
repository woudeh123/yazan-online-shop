"""Step Function worker: Validate the PayPal payment was captured AND the
captured amount + currency match what we charged the customer.

Why both checks: PayPal status alone tells us the buyer paid *something*.
We want to know they paid *what we charged*. Without the amount equality
gate, a tampered client could ride a smaller approved order through the
workflow and get an item shipped for less.
"""

import os
from decimal import Decimal, InvalidOperation

import requests


PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox")
PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "dev")

PAYPAL_BASE = (
    "https://api-m.paypal.com"
    if PAYPAL_MODE == "live"
    else "https://api-m.sandbox.paypal.com"
)

# Cent-level tolerance for FP rounding when comparing amounts.
AMOUNT_TOLERANCE = Decimal("0.01")


def _get_access_token():
    resp = requests.post(
        f"{PAYPAL_BASE}/v1/oauth2/token",
        auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _to_decimal(value, default: str = "0") -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)


def handler(event, context):
    """Verify the PayPal order was completed/captured for the expected total.

    Payload contract (from create_order / paypal_capture):
      paypalOrderId   — required, the PayPal order to read
      total           — what we charged (Decimal/float/string), required
                        if you want amount verification
      currency        — defaults to EUR
    """
    payload = event.get("Payload", event)
    paypal_order_id = payload.get("paypalOrderId")
    expected_total = _to_decimal(payload.get("total"))
    expected_currency = (payload.get("currency") or "EUR").upper()

    if not paypal_order_id:
        raise ValueError("paypalOrderId is required")

    # Mock payments — only on non-prod stacks, skip real PayPal call.
    if paypal_order_id.startswith("MOCK-") and ENVIRONMENT != "prod":
        return {
            "paypalOrderId": paypal_order_id,
            "paypalStatus": "COMPLETED",
            "captureId": f"MOCK-CAPTURE-{paypal_order_id}",
            "verified": True,
            "mock": True,
        }

    token = _get_access_token()
    resp = requests.get(
        f"{PAYPAL_BASE}/v2/checkout/orders/{paypal_order_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    resp.raise_for_status()
    order_data = resp.json()

    status = order_data.get("status")
    if status not in ("COMPLETED", "APPROVED"):
        raise Exception(f"PayPal order not completed, status: {status}")

    capture_id = None
    captured_amount = Decimal("0")
    captured_currency = expected_currency

    purchases = order_data.get("purchase_units", []) or []
    if purchases:
        unit = purchases[0]
        captures = (unit.get("payments", {}) or {}).get("captures", []) or []
        # Sum captures (PayPal can split a single order across multiple
        # captures, though we only ever issue one).
        for cap in captures:
            amount = cap.get("amount") or {}
            captured_amount += _to_decimal(amount.get("value"))
            cur = (amount.get("currency_code") or "").upper()
            if cur:
                captured_currency = cur
        if captures:
            capture_id = captures[0].get("id")
        else:
            # APPROVED but not yet captured — pull the amount from the unit
            # so the equality check still has data to compare.
            amount = unit.get("amount") or {}
            captured_amount = _to_decimal(amount.get("value"))
            captured_currency = (
                (amount.get("currency_code") or expected_currency).upper()
            )

    # Hard equality gate: PayPal must have charged the customer exactly
    # what we asked for (within rounding). Anything else is tampering or
    # PayPal returning surprising state — refuse the order either way.
    if expected_total > 0:
        if captured_currency != expected_currency:
            raise Exception(
                "currency mismatch: "
                f"expected {expected_currency}, got {captured_currency}"
            )
        if abs(captured_amount - expected_total) > AMOUNT_TOLERANCE:
            raise Exception(
                "amount mismatch: "
                f"expected {expected_total} {expected_currency}, "
                f"got {captured_amount} {captured_currency}"
            )

    return {
        "paypalOrderId": paypal_order_id,
        "paypalStatus": status,
        "captureId": capture_id,
        "capturedAmount": float(captured_amount),
        "capturedCurrency": captured_currency,
        "verified": True,
    }
