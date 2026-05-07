"""Build a German UStG-compliant PDF invoice for an order.

Uses reportlab (must be in the Lambda Layer's requirements). Returns the PDF
bytes ready to attach to an email or upload to S3.

Layout: A4, single-page, header with shop name + address, customer block,
itemised table, totals (net, 19% VAT, gross). Invoice number derived from
order id so it's stable across regenerations.
"""

import io
from datetime import datetime, timezone
from decimal import Decimal

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


SHOP_NAME = "OUDEH"
SHOP_ADDRESS = "Yazan Oudeh\nDeutschland"
SHOP_CONTACT = "oudeh.yazan0@gmail.com"
VAT_RATE = Decimal("0.19")  # German standard VAT


def _eur(amount) -> str:
    return f"{Decimal(str(amount)):.2f} €".replace(".", ",")


def invoice_number(order_id: str, created_at: str | None) -> str:
    """Stable invoice number: YYYY-<short order id>. The short id keeps the
    number readable while still uniquely tied to the order."""
    year = (created_at or datetime.now(timezone.utc).isoformat())[:4]
    return f"{year}-{order_id[:8].upper()}"


def build_invoice_pdf(order: dict) -> bytes:
    """Return PDF bytes for the given order dict (matches DynamoDB shape)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    inv_no = invoice_number(order.get("orderId", ""), order.get("createdAt"))
    customer = order.get("customer") or {}

    # Header
    c.setFont("Helvetica-Bold", 22)
    c.drawString(20 * mm, height - 25 * mm, SHOP_NAME)
    c.setFont("Helvetica", 9)
    y = height - 32 * mm
    for line in SHOP_ADDRESS.split("\n"):
        c.drawString(20 * mm, y, line)
        y -= 4 * mm
    c.drawString(20 * mm, y, SHOP_CONTACT)

    # Right side: invoice meta
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(width - 20 * mm, height - 25 * mm, "Rechnung")
    c.setFont("Helvetica", 9)
    c.drawRightString(width - 20 * mm, height - 32 * mm, f"Rechnungsnr.: {inv_no}")
    c.drawRightString(
        width - 20 * mm, height - 37 * mm,
        f"Datum: {datetime.now(timezone.utc).strftime('%d.%m.%Y')}",
    )
    c.drawRightString(width - 20 * mm, height - 42 * mm, f"Bestellnr.: {order.get('orderId', '')[:13]}")

    # Customer block
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, height - 60 * mm, "Rechnungsempfänger")
    c.setFont("Helvetica", 10)
    cy = height - 66 * mm
    for line in [
        customer.get("name", ""),
        customer.get("street", ""),
        f"{customer.get('zip', '')} {customer.get('city', '')}".strip(),
        customer.get("email", ""),
    ]:
        if line:
            c.drawString(20 * mm, cy, line)
            cy -= 5 * mm

    # Items table header
    table_top = height - 100 * mm
    c.setFillColorRGB(0.95, 0.95, 0.95)
    c.rect(20 * mm, table_top - 6 * mm, width - 40 * mm, 7 * mm, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(22 * mm, table_top - 4 * mm, "Artikel")
    c.drawRightString(width - 80 * mm, table_top - 4 * mm, "Menge")
    c.drawRightString(width - 50 * mm, table_top - 4 * mm, "Einzelpreis")
    c.drawRightString(width - 22 * mm, table_top - 4 * mm, "Gesamt")

    # Items
    c.setFont("Helvetica", 9)
    row_y = table_top - 12 * mm
    subtotal = Decimal("0")
    for item in order.get("items", []) or []:
        name = str(item.get("name", "?"))[:60]
        qty = int(item.get("quantity", 1) or 1)
        price = Decimal(str(item.get("price", 0) or 0))
        line_total = price * qty
        subtotal += line_total

        c.drawString(22 * mm, row_y, name)
        c.drawRightString(width - 80 * mm, row_y, str(qty))
        c.drawRightString(width - 50 * mm, row_y, _eur(price))
        c.drawRightString(width - 22 * mm, row_y, _eur(line_total))
        row_y -= 6 * mm

    # Totals — German invoices show net + VAT + gross separately even when the
    # listed prices are gross (which is our case for B2C). We back-calculate
    # the net from the gross total to keep the maths consistent.
    gross = subtotal + Decimal(str(order.get("shipping", 0) or 0))
    net = (gross / (Decimal("1") + VAT_RATE)).quantize(Decimal("0.01"))
    vat = gross - net

    totals_y = row_y - 8 * mm
    c.line(width - 80 * mm, totals_y + 6 * mm, width - 22 * mm, totals_y + 6 * mm)
    c.setFont("Helvetica", 9)
    c.drawRightString(width - 50 * mm, totals_y, "Nettobetrag:")
    c.drawRightString(width - 22 * mm, totals_y, _eur(net))
    c.drawRightString(width - 50 * mm, totals_y - 5 * mm, f"+ 19% MwSt.:")
    c.drawRightString(width - 22 * mm, totals_y - 5 * mm, _eur(vat))
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(width - 50 * mm, totals_y - 12 * mm, "Gesamtbetrag:")
    c.drawRightString(width - 22 * mm, totals_y - 12 * mm, _eur(gross))

    # Footer
    c.setFont("Helvetica", 8)
    c.setFillColorRGB(0.4, 0.4, 0.4)
    footer = (
        "Vielen Dank für deinen Einkauf bei OUDEH. "
        "Bei Rückfragen: oudeh.yazan0@gmail.com"
    )
    c.drawCentredString(width / 2, 20 * mm, footer)

    c.showPage()
    c.save()
    return buf.getvalue()
