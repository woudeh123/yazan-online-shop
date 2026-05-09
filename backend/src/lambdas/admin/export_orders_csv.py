"""Admin endpoint: export orders as CSV for the accountant.

Query params:
  - from=YYYY-MM-DD (inclusive, optional, defaults to 90 days ago)
  - to=YYYY-MM-DD   (inclusive, optional, defaults to today)

Returns one row per order with VAT split out (German invoices show net + 19%
VAT + gross). Encoded as a CSV download with a sensible filename.
"""

import csv
import io
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shared.audit import log as audit_log
from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_orders_table

VAT_RATE = Decimal("0.19")


def _parse_date(s: str | None, default: datetime) -> datetime:
    if not s:
        return default
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return default


def handler(event, context):
    if not is_admin(event):
        return {
            "statusCode": 403,
            "headers": {"Content-Type": "application/json"},
            "body": '{"error":"Forbidden"}',
        }

    qs = event.get("queryStringParameters") or {}
    now = datetime.now(timezone.utc)
    date_from = _parse_date(qs.get("from"), now - timedelta(days=90))
    date_to = _parse_date(qs.get("to"), now) + timedelta(days=1)  # inclusive

    items = get_orders_table().scan().get("Items", [])

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([
        "OrderId", "Datum", "Status", "Zahlungsart", "Zahlungsstatus",
        "Kundenname", "E-Mail", "Strasse", "PLZ", "Stadt",
        "Brutto (EUR)", "Netto (EUR)", "MwSt 19% (EUR)",
        "Rabatt (EUR)", "Gutschein-Code", "Trackingnr.",
    ])

    matched = 0
    total_gross = Decimal("0")
    for o in items:
        try:
            created = datetime.fromisoformat((o.get("createdAt") or "").replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        if created < date_from or created >= date_to:
            continue

        gross = Decimal(str(o.get("total", 0) or 0))
        net = (gross / (Decimal("1") + VAT_RATE)).quantize(Decimal("0.01"))
        vat = gross - net
        customer = o.get("customer") or {}
        discount = o.get("discount") or 0

        writer.writerow([
            o.get("orderId", ""),
            created.strftime("%Y-%m-%d %H:%M"),
            o.get("orderStatus", ""),
            o.get("paymentMethod", ""),
            o.get("paymentStatus", ""),
            customer.get("name", ""),
            customer.get("email", ""),
            customer.get("street", ""),
            customer.get("zip", ""),
            customer.get("city", ""),
            f"{float(gross):.2f}",
            f"{float(net):.2f}",
            f"{float(vat):.2f}",
            f"{float(discount):.2f}",
            o.get("couponCode", "") or "",
            o.get("trackingNumber", "") or "",
        ])
        matched += 1
        total_gross += gross

    audit_log(
        actor_user_id=get_user_id(event) or "",
        actor_email=get_user_email(event),
        action="orders.csv_export",
        target_type="report",
        target_id="orders",
        details={
            "from": date_from.date().isoformat(),
            "to": (date_to - timedelta(days=1)).date().isoformat(),
            "rows": str(matched),
            "totalGross": f"{float(total_gross):.2f}",
        },
    )

    filename = f"oudeh-orders-{date_from.date()}-to-{(date_to - timedelta(days=1)).date()}.csv"
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
        # Excel needs the BOM to recognise UTF-8 encoded CSVs (umlauts!)
        "body": "﻿" + buf.getvalue(),
    }
