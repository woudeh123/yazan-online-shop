"""Admin endpoint: founder-dashboard metrics.

Single Lambda that scans Orders + Products + AdSpend + Goals and returns
everything the dashboard UI needs in one shot. Scans are fine at this
volume (<10k orders, ~40 products). If the shop grows past ~100k orders,
replace the orders scan with a nightly precomputed summary table.

Returned metrics:
  revenue.{today,last7,last30,all}        — gross sales by bucket
  orderCount.{today,last7,last30,all}     — paid order count
  averageOrderValueLast30                 — mean total of paid orders
  netProfitLast30                         — revenue − COGS − ad spend
  grossProfitLast30                       — revenue − COGS
  profitMarginPctLast30                   — netProfitLast30 / revenue * 100
  adSpendLast30                           — Σ AdSpend rows in window
  roasLast30                              — revenue / adSpend (None if no spend)
  revenueTrendPct                         — last30 vs previous30 revenue
  revenueLast30PerDay                     — 30-element series for sparkline
  goal.{month,profitGoal,progressPct}     — current-month goal progress
  topProductsLast30                       — by revenue (kept for back-compat)
  profitLeadersLast30                     — by gross profit (price-cost)*qty
  deadStock                               — products with stock>0 and 0 units sold ≥60d
  inventoryWarnings                       — products with stock<5 OR stock 0 etc.
  returnRateLast30Pct                     — refunded / paid (last 30d)
  generatedAt                             — ISO timestamp
"""

import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import (
    get_ad_spend_table,
    get_goals_table,
    get_orders_table,
    get_products_table,
)
from shared.response import error, success

PAID_STATUSES = {"paid", "completed"}
REFUNDED_STATUSES = {"refunded"}
LOW_STOCK_THRESHOLD = 5
DEAD_STOCK_DAYS = 60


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


def _load_products() -> dict[str, dict]:
    """Map productId → product row (with cost, stock, name, price)."""
    table = get_products_table()
    items = table.scan().get("Items", [])
    return {p["id"]: p for p in items if p.get("id")}


def _load_ad_spend(window_start: date, window_end: date) -> Decimal:
    """Sum ad spend within [window_start, window_end] inclusive."""
    table = get_ad_spend_table()
    items = table.scan().get("Items", [])
    total = Decimal("0")
    for r in items:
        d = r.get("date") or ""
        try:
            ad_date = date.fromisoformat(d)
        except (ValueError, TypeError):
            continue
        if window_start <= ad_date <= window_end:
            total += Decimal(str(r.get("amount") or 0))
    return total


def _current_month_goal(now: datetime) -> tuple[str, Decimal]:
    month = now.strftime("%Y-%m")
    item = get_goals_table().get_item(Key={"month": month}).get("Item")
    if not item:
        return month, Decimal("0")
    return month, Decimal(str(item.get("profitGoal") or 0))


def _pct(numerator, denominator) -> float | None:
    if not denominator:
        return None
    return float(numerator) / float(denominator) * 100.0


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    orders = get_orders_table().scan().get("Items", [])
    products = _load_products()
    now = datetime.now(timezone.utc)
    today = now.date()

    # ── Aggregations over orders ────────────────────────────────────────────
    revenue = defaultdict(lambda: Decimal("0"))
    order_count = defaultdict(int)
    product_revenue = Counter()
    product_units = Counter()
    product_profit = defaultdict(lambda: Decimal("0"))
    cogs_last30 = Decimal("0")
    last30_totals: list[float] = []
    revenue_last30_per_day: dict[date, Decimal] = {
        today - timedelta(days=i): Decimal("0") for i in range(30)
    }
    revenue_prev30 = Decimal("0")
    paid_count_last30 = 0
    refund_count_last30 = 0
    last_sold_at: dict[str, datetime] = {}

    for o in orders:
        status = (o.get("paymentStatus") or "").lower()
        created = _parse_iso(o.get("createdAt", ""))
        if not created:
            continue
        delta = now - created
        total = Decimal(str(o.get("total", 0) or 0))

        # Refund stats live in their own window only.
        if status in REFUNDED_STATUSES and delta <= timedelta(days=30):
            refund_count_last30 += 1
            continue

        if status not in PAID_STATUSES:
            continue

        for b in _bucket(now, created):
            revenue[b] += total
            order_count[b] += 1

        if delta <= timedelta(days=30):
            last30_totals.append(float(total))
            paid_count_last30 += 1
            d = created.astimezone(timezone.utc).date()
            if d in revenue_last30_per_day:
                revenue_last30_per_day[d] += total

            for it in o.get("items", []) or []:
                pid = it.get("productId") or it.get("name", "")
                name = it.get("name", "?")
                qty = int(it.get("quantity", 1) or 1)
                price = Decimal(str(it.get("price", 0) or 0))
                line_revenue = price * qty
                product_revenue[(pid, name)] += float(line_revenue)
                product_units[(pid, name)] += qty
                last_sold_at[pid] = max(
                    last_sold_at.get(pid, created), created
                )

                # Lookup current product cost; if missing, assume 0 (transparent
                # — admin will see "set cost" prompt in profit-leader table).
                prod = products.get(pid) or {}
                cost = Decimal(str(prod.get("cost") or 0))
                line_cogs = cost * qty
                cogs_last30 += line_cogs
                product_profit[(pid, name)] += line_revenue - line_cogs
        elif timedelta(days=30) < delta <= timedelta(days=60):
            revenue_prev30 += total

    avg_order = sum(last30_totals) / len(last30_totals) if last30_totals else 0

    # ── Profit / margin / ad spend / ROAS ───────────────────────────────────
    revenue_last30 = revenue["last30"]
    gross_profit_last30 = revenue_last30 - cogs_last30

    ad_window_start = today - timedelta(days=29)
    ad_spend_last30 = _load_ad_spend(ad_window_start, today)

    net_profit_last30 = gross_profit_last30 - ad_spend_last30
    margin_pct = _pct(net_profit_last30, revenue_last30)
    roas = float(revenue_last30 / ad_spend_last30) if ad_spend_last30 > 0 else None

    trend_pct = _pct(revenue_last30 - revenue_prev30, revenue_prev30)

    # ── Goal progress (current calendar month) ──────────────────────────────
    month_key, profit_goal = _current_month_goal(now)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    profit_mtd = Decimal("0")
    revenue_mtd = Decimal("0")
    ad_spend_mtd = _load_ad_spend(month_start.date(), today)
    for o in orders:
        status = (o.get("paymentStatus") or "").lower()
        if status not in PAID_STATUSES:
            continue
        created = _parse_iso(o.get("createdAt", ""))
        if not created or created < month_start:
            continue
        total = Decimal(str(o.get("total", 0) or 0))
        revenue_mtd += total
        cogs_mtd = Decimal("0")
        for it in o.get("items", []) or []:
            pid = it.get("productId") or ""
            qty = int(it.get("quantity", 1) or 1)
            cost = Decimal(str((products.get(pid) or {}).get("cost") or 0))
            cogs_mtd += cost * qty
        profit_mtd += total - cogs_mtd
    profit_mtd -= ad_spend_mtd
    goal_progress = _pct(profit_mtd, profit_goal) if profit_goal > 0 else None

    # ── Top products / profit leaders ───────────────────────────────────────
    top_products = [
        {
            "productId": pid,
            "name": name,
            "revenue": round(rev, 2),
            "units": product_units[(pid, name)],
        }
        for ((pid, name), rev) in product_revenue.most_common(5)
    ]

    profit_leaders_sorted = sorted(
        product_profit.items(), key=lambda kv: kv[1], reverse=True
    )[:5]
    profit_leaders = []
    for (pid, name), profit in profit_leaders_sorted:
        prod = products.get(pid) or {}
        has_cost = Decimal(str(prod.get("cost") or 0)) > 0
        profit_leaders.append({
            "productId": pid,
            "name": name,
            "units": product_units[(pid, name)],
            "revenue": round(product_revenue[(pid, name)], 2),
            "profit": float(round(profit, 2)),
            "hasCost": has_cost,
        })

    # ── Inventory: dead stock + low-stock warnings ──────────────────────────
    dead_stock = []
    low_stock = []
    dead_cutoff = now - timedelta(days=DEAD_STOCK_DAYS)
    for pid, p in products.items():
        stock = int(p.get("stock") or 0)
        name = p.get("name") or "?"
        price = float(p.get("price") or 0)
        last_sold = last_sold_at.get(pid)
        if stock > 0 and (last_sold is None or last_sold < dead_cutoff):
            days_idle = (
                int((now - last_sold).days) if last_sold else None
            )
            dead_stock.append({
                "productId": pid,
                "name": name,
                "stock": stock,
                "price": price,
                "tiedUpCapital": round(
                    float(Decimal(str(p.get("cost") or p.get("price") or 0))) * stock,
                    2,
                ),
                "daysIdle": days_idle,
            })
        if 0 < stock < LOW_STOCK_THRESHOLD:
            low_stock.append({
                "productId": pid,
                "name": name,
                "stock": stock,
            })

    dead_stock.sort(key=lambda r: r["tiedUpCapital"], reverse=True)
    low_stock.sort(key=lambda r: r["stock"])

    return_rate_pct = _pct(refund_count_last30, paid_count_last30 + refund_count_last30)

    # Sparkline series: oldest day first so the SVG draws left-to-right.
    revenue_series = [
        {"date": d.isoformat(), "revenue": float(revenue_last30_per_day[d])}
        for d in sorted(revenue_last30_per_day.keys())
    ]

    payload = {
        "generatedAt": now.isoformat(),
        "revenue": {k: float(v) for k, v in revenue.items()},
        "orderCount": dict(order_count),
        "averageOrderValueLast30": round(avg_order, 2),
        "topProductsLast30": top_products,
        "profitLeadersLast30": profit_leaders,
        "deadStock": dead_stock[:10],
        "inventoryWarnings": low_stock[:10],
        "grossProfitLast30": float(round(gross_profit_last30, 2)),
        "netProfitLast30": float(round(net_profit_last30, 2)),
        "profitMarginPctLast30": (
            round(margin_pct, 1) if margin_pct is not None else None
        ),
        "adSpendLast30": float(round(ad_spend_last30, 2)),
        "roasLast30": round(roas, 2) if roas is not None else None,
        "revenueTrendPct": (
            round(trend_pct, 1) if trend_pct is not None else None
        ),
        "revenueLast30PerDay": revenue_series,
        "returnRateLast30Pct": (
            round(return_rate_pct, 1) if return_rate_pct is not None else None
        ),
        "goal": {
            "month": month_key,
            "profitGoal": float(profit_goal),
            "profitMtd": float(round(profit_mtd, 2)),
            "revenueMtd": float(round(revenue_mtd, 2)),
            "progressPct": (
                round(goal_progress, 1) if goal_progress is not None else None
            ),
        },
    }
    return success(json.loads(json.dumps(payload, cls=_DecimalEncoder)))
