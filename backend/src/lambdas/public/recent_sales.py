"""Public endpoint: list of anonymised recent paid orders for social-proof
notifications on the storefront ("Anna aus Berlin hat … gekauft").

Anonymisation rules:
  - Only first name + first letter of city are exposed (e.g. "Anna aus B.")
  - No order id, email, full address, or amount
  - Only orders <= 7 days old, max 20 entries
"""

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.dynamodb import get_orders_table
from shared.response import error, success

PAID_STATUSES = {"paid", "completed"}
MAX_ENTRIES = 20
LOOKBACK_DAYS = 7


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _first_name(full_name: str) -> str:
    return (full_name or "").split()[0] if full_name else "Jemand"


def _short_city(city: str) -> str:
    """Returns the city's first letter + period — 'Berlin' → 'B.'. Keeps
    geographic flavour without doxxing the customer."""
    c = (city or "").strip()
    return f"{c[0].upper()}." if c else "DE"


def handler(event, context):
    table = get_orders_table()
    try:
        items = table.scan().get("Items", [])
    except Exception as e:
        print(f"recent_sales scan failed: {e}")
        return error("Failed to load recent sales", 500)

    cutoff = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
    out = []
    for o in items:
        if (o.get("paymentStatus") or "").lower() not in PAID_STATUSES:
            continue
        try:
            created = datetime.fromisoformat(
                (o.get("createdAt") or "").replace("Z", "+00:00")
            )
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        if created < cutoff:
            continue

        customer = o.get("customer") or {}
        # Pick the first item's name as the "what was bought" hint
        items_list = o.get("items") or []
        product_name = (items_list[0].get("name") if items_list else None) or "ein Produkt"

        out.append(
            {
                "name": _first_name(customer.get("name", "")),
                "city": _short_city(customer.get("city", "")),
                "product": product_name,
                "createdAt": o.get("createdAt"),
            }
        )

    out.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    out = out[:MAX_ENTRIES]
    return success(json.loads(json.dumps(out, cls=_DecimalEncoder)))
