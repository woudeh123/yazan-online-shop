"""Admin endpoint: aggregate sales metrics for the dashboard.

Pulls every order with paymentStatus in {paid, completed} and computes:
  - Revenue today / last 7 days / last 30 days / all time
  - Order count per bucket
  - Top 5 products by revenue (last 30 days)
  - Average order value (last 30 days)

Reasonable for current volume; switch to a precomputed nightly summary table
if/when order count grows past ~100k.
"""

import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_orders_table
from shared.response import error, success

PAID_STATUSES = {"paid", "completed"}


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _bucket(now: datetime, created: datetime) -> set[str]:
    """Return all bucket-names this order belongs to (today/7d/30d/all)."""
    buckets = {"all"}
    delta = now - created
    if delta < timedelta(days=1) and now.date() == created.date():
        buckets.add("today")
    if delta <= timedelta(days=7):
        buckets.add("last7")
    if delta <= timedelta(days=30):
        buckets.add("last30")
    return buckets


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    table = get_orders_table()
    items = table.scan().get("Items", [])

    paid = [o for o in items if (o.get("paymentStatus") or "").lower() in PAID_STATUSES]

    now = datetime.now(timezone.utc)
    revenue = defaultdict(lambda: Decimal("0"))
    order_count = defaultdict(int)
    product_revenue = Counter()
    product_units = Counter()
    last30_totals = []

    for o in paid:
        try:
            created = datetime.fromisoformat((o.get("createdAt") or "").replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue

        total = Decimal(str(o.get("total", 0) or 0))
        for b in _bucket(now, created):
            revenue[b] += total
            order_count[b] += 1
        if (now - created) <= timedelta(days=30):
            last30_totals.append(float(total))
            for it in o.get("items", []) or []:
                pid = it.get("productId") or it.get("name", "")
                qty = int(it.get("quantity", 1) or 1)
                price = Decimal(str(it.get("price", 0) or 0))
                product_revenue[(pid, it.get("name", "?"))] += float(price * qty)
                product_units[(pid, it.get("name", "?"))] += qty

    avg_order = (
        sum(last30_totals) / len(last30_totals) if last30_totals else 0
    )

    top = product_revenue.most_common(5)
    top_products = [
        {
            "productId": pid,
            "name": name,
            "revenue": round(rev, 2),
            "units": product_units[(pid, name)],
        }
        for ((pid, name), rev) in top
    ]

    payload = {
        "generatedAt": now.isoformat(),
        "revenue": {k: float(v) for k, v in revenue.items()},
        "orderCount": dict(order_count),
        "averageOrderValueLast30": round(avg_order, 2),
        "topProductsLast30": top_products,
    }
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)))
