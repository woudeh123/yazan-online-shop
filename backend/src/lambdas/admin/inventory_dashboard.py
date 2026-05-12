"""Admin endpoint: inventory analytics dashboard.

Returns a comprehensive per-product analytics payload so the admin can
decide on:
  - what to restock (and how much)
  - what to put on sale (dead stock, suggested discount)
  - which products earn the most profit
  - which products are tying up capital with no movement

Single Lambda that scans Orders + Products and aggregates in memory.
Same trade-off as sales_dashboard: scans are fine at our volume; when we
pass ~100k orders we replace this with a precomputed summary row.

Query params:
  format=csv  → returns a CSV download of the per-product table
                instead of the JSON payload.

Response shape (JSON):
  generatedAt          — ISO timestamp
  summary              — KPI tiles (see _build_summary)
  products             — full per-product list (see _build_product_row)
  restockRecommendations — top urgent restocks (subset of products)
  saleCandidates       — dead-stock items with suggested discount
"""

import csv
import io
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_orders_table, get_products_table
from shared.response import error, success

PAID_STATUSES = {"paid", "completed"}

LOW_STOCK_THRESHOLD = 5
DEAD_STOCK_IDLE_DAYS = 60
CRITICAL_DAYS_OF_STOCK = 14
REORDER_TARGET_DAYS = 30

# Discount staircase for dead-stock sale suggestions.
SALE_TIERS = [
    (180, 50),  # idle ≥ 180d  → 50 % off
    (120, 30),  # idle ≥ 120d  → 30 % off
    (60, 15),   # idle ≥ 60d   → 15 % off
]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _parse_iso(s: str) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _dec(v) -> Decimal:
    """Coerce to Decimal, falling back to 0 for None / unparseable input."""
    try:
        return Decimal(str(v if v is not None else 0))
    except (ValueError, TypeError):
        return Decimal("0")


def _aggregate_orders(orders: list[dict], now: datetime) -> dict:
    """Walk orders once, return per-product stats keyed by productId.

    For each product we track:
      sold30d, sold90d, soldAll, revenue30d, revenueAll, profit30d,
      lastSoldAt.
    """
    stats: dict[str, dict] = defaultdict(lambda: {
        "sold30d": 0,
        "sold90d": 0,
        "soldAll": 0,
        "revenue30d": Decimal("0"),
        "revenueAll": Decimal("0"),
        "profit30d": Decimal("0"),
        "lastSoldAt": None,
        # Resolved name in case the product was deleted (update_inventory
        # currently deletes on stock=0 — see technical-debt/risks.md #3).
        # We still want to report historic sales of that ghost item.
        "ghostName": None,
    })

    for o in orders:
        status = (o.get("paymentStatus") or "").lower()
        if status not in PAID_STATUSES:
            continue
        created = _parse_iso(o.get("createdAt", ""))
        if not created:
            continue
        delta = now - created

        for it in o.get("items", []) or []:
            pid = it.get("productId") or ""
            if not pid:
                continue
            qty = int(it.get("quantity", 1) or 1)
            price = _dec(it.get("price"))
            cost = _dec(it.get("cost"))  # Order-line snapshot if we ever store it; usually 0.
            line_revenue = price * qty
            row = stats[pid]
            row["ghostName"] = row["ghostName"] or it.get("name")

            row["soldAll"] += qty
            row["revenueAll"] += line_revenue

            if delta <= timedelta(days=30):
                row["sold30d"] += qty
                row["revenue30d"] += line_revenue
                # Order-line "cost" is the historical COGS if present, else
                # 0 — the per-product current cost is added later when we
                # join with the products table.
                row["profit30d"] += line_revenue - (cost * qty)

            if delta <= timedelta(days=90):
                row["sold90d"] += qty

            ls = row["lastSoldAt"]
            if ls is None or created > ls:
                row["lastSoldAt"] = created

    return stats


def _classify_status(stock: int, days_idle: int | None, days_of_stock_left: float | None) -> str:
    """One-word status label used by the UI to color-code the row."""
    if stock <= 0:
        return "oos"
    if days_of_stock_left is not None and days_of_stock_left < CRITICAL_DAYS_OF_STOCK:
        return "critical"
    if days_idle is not None and days_idle >= DEAD_STOCK_IDLE_DAYS:
        return "dead"
    if stock < LOW_STOCK_THRESHOLD:
        return "low"
    return "healthy"


def _sale_discount_pct(days_idle: int | None) -> int | None:
    if days_idle is None:
        return None
    for cutoff, pct in SALE_TIERS:
        if days_idle >= cutoff:
            return pct
    return None


def _build_product_row(product: dict, sales: dict, now: datetime) -> dict:
    """Merge a product row with its aggregated sales stats."""
    stock = int(product.get("stock") or 0)
    price = _dec(product.get("price"))
    cost = _dec(product.get("cost"))

    sold_30d = sales.get("sold30d", 0)
    last_sold = sales.get("lastSoldAt")

    # Sales velocity: units/day over the last 30d. Used for both
    # days-of-stock-left and the reorder quantity suggestion. We keep it
    # at 0 for products with no recent sales so we don't divide later.
    velocity_30d = round(sold_30d / 30.0, 3) if sold_30d > 0 else 0.0

    days_of_stock_left = round(stock / velocity_30d, 1) if velocity_30d > 0 else None
    days_idle = int((now - last_sold).days) if last_sold else None
    if days_idle is None and product.get("createdAt"):
        # If the product was never sold, idle days = age since creation.
        created = _parse_iso(product.get("createdAt"))
        days_idle = int((now - created).days) if created else None

    # Recompute profit_30d using the CURRENT product cost (more accurate
    # than the order-line snapshot which is often 0).
    recomputed_profit_30d = (sales.get("revenue30d", Decimal("0"))) - (cost * sold_30d)

    status = _classify_status(stock, days_idle, days_of_stock_left)

    reorder_qty = None
    if velocity_30d > 0 and (days_of_stock_left is not None and days_of_stock_left < CRITICAL_DAYS_OF_STOCK):
        reorder_qty = max(0, math.ceil(velocity_30d * REORDER_TARGET_DAYS) - stock)
        # Out-of-stock with active demand → still suggest the full target.
        if stock == 0:
            reorder_qty = math.ceil(velocity_30d * REORDER_TARGET_DAYS)
    elif stock == 0 and sales.get("soldAll", 0) > 0:
        # Was selling, now zero stock and no recent velocity — suggest a
        # conservative replenishment based on 90-day history.
        avg_90d = sales.get("sold90d", 0) / 90.0
        if avg_90d > 0:
            reorder_qty = math.ceil(avg_90d * REORDER_TARGET_DAYS)

    sale_pct = _sale_discount_pct(days_idle) if (stock > 0 and sold_30d == 0) else None

    return {
        "productId": product.get("id"),
        "name": product.get("name") or sales.get("ghostName") or "?",
        "category": product.get("category") or "",
        "image": (product.get("images") or [None])[0],
        "price": float(price),
        "cost": float(cost),
        "stock": stock,
        "inventoryValue": float(round(cost * stock, 2)),
        "retailValue": float(round(price * stock, 2)),
        "sold30d": sold_30d,
        "sold90d": sales.get("sold90d", 0),
        "soldAll": sales.get("soldAll", 0),
        "revenue30d": float(round(sales.get("revenue30d", Decimal("0")), 2)),
        "revenueAll": float(round(sales.get("revenueAll", Decimal("0")), 2)),
        "profit30d": float(round(recomputed_profit_30d, 2)),
        "lastSoldAt": last_sold.isoformat() if last_sold else None,
        "daysIdle": days_idle,
        "velocity30d": velocity_30d,
        "daysOfStockLeft": days_of_stock_left,
        "reorderQty": reorder_qty,
        "saleDiscountPct": sale_pct,
        "status": status,
        "hasCost": cost > 0,
    }


def _build_summary(rows: list[dict]) -> dict:
    """KPI tiles for the top of the page."""
    inv_value = sum(r["inventoryValue"] for r in rows)
    retail_value = sum(r["retailValue"] for r in rows)
    dead_value = sum(r["inventoryValue"] for r in rows if r["status"] == "dead")

    counts = defaultdict(int)
    for r in rows:
        counts[r["status"]] += 1

    reorder_urgent = sum(1 for r in rows if r["reorderQty"] and r["reorderQty"] > 0)
    sale_candidates = sum(1 for r in rows if r["saleDiscountPct"])

    return {
        "totalProducts": len(rows),
        "totalInventoryValue": round(inv_value, 2),
        "totalRetailValue": round(retail_value, 2),
        "deadStockValue": round(dead_value, 2),
        "outOfStockCount": counts["oos"],
        "lowStockCount": counts["low"],
        "criticalCount": counts["critical"],
        "deadStockCount": counts["dead"],
        "healthyCount": counts["healthy"],
        "reorderUrgentCount": reorder_urgent,
        "saleCandidateCount": sale_candidates,
    }


def _to_csv(rows: list[dict]) -> str:
    """Per-product table as CSV. Excel-friendly column order."""
    buf = io.StringIO()
    cols = [
        "name", "category", "stock", "price", "cost",
        "inventoryValue", "retailValue",
        "sold30d", "sold90d", "soldAll",
        "revenue30d", "revenueAll", "profit30d",
        "velocity30d", "daysOfStockLeft", "daysIdle",
        "reorderQty", "saleDiscountPct", "status", "lastSoldAt",
    ]
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    return buf.getvalue()


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    qs = event.get("queryStringParameters") or {}
    want_csv = (qs.get("format") or "").lower() == "csv"

    now = datetime.now(timezone.utc)
    products = get_products_table().scan().get("Items", [])
    orders = get_orders_table().scan().get("Items", [])

    sales_stats = _aggregate_orders(orders, now)

    # Build one row per product. Products that were deleted but still
    # have order history are intentionally NOT surfaced here — admin
    # cares about what's currently sellable.
    rows = [_build_product_row(p, sales_stats.get(p.get("id"), {}), now) for p in products]
    # Default sort: most urgent first (lowest days-of-stock, then dead stock).
    rows.sort(key=lambda r: (
        r["status"] != "critical",
        r["status"] != "oos",
        r["status"] != "low",
        -(r["profit30d"] or 0),
    ))

    if want_csv:
        body = _to_csv(rows)
        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "text/csv; charset=utf-8",
                "Content-Disposition": (
                    f'attachment; filename="inventory-{now.strftime("%Y%m%d")}.csv"'
                ),
                "Access-Control-Allow-Origin": "*",
            },
            "body": body,
        }

    restock_recommendations = sorted(
        [r for r in rows if r["reorderQty"] and r["reorderQty"] > 0],
        key=lambda r: (r["daysOfStockLeft"] if r["daysOfStockLeft"] is not None else 0),
    )[:10]

    sale_candidates = sorted(
        [r for r in rows if r["saleDiscountPct"]],
        key=lambda r: -r["inventoryValue"],
    )[:10]

    payload = {
        "generatedAt": now.isoformat(),
        "summary": _build_summary(rows),
        "products": rows,
        "restockRecommendations": restock_recommendations,
        "saleCandidates": sale_candidates,
    }
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)))
