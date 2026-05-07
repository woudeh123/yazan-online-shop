"""SES mail helpers — shared between order workflow and admin status updates.

All HTML body builders escape user-controlled values via html.escape so an
attacker can't inject HTML/JS into the rendered mail.
"""

import html
import os

import boto3

_ses = None


def _client():
    global _ses
    if _ses is None:
        _ses = boto3.client("ses")
    return _ses


FROM_EMAIL = os.environ.get("SES_EMAIL_FROM", "")
FROM_NAME = os.environ.get("SES_FROM_NAME", "OUDEH Shop")
FROM_SOURCE = f"{FROM_NAME} <{FROM_EMAIL}>" if FROM_EMAIL else ""


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


CARRIER_TRACKING_URLS = {
    "dhl": "https://www.dhl.de/de/privatkunden/dhl-sendungsverfolgung.html?piececode={tn}",
    "dpd": "https://tracking.dpd.de/status/de_DE/parcel/{tn}",
    "hermes": "https://www.myhermes.de/empfangen/sendungsverfolgung/sendungsinformation/#{tn}",
    "ups": "https://www.ups.com/track?loc=de_DE&tracknum={tn}",
    "gls": "https://gls-group.com/DE/de/paketverfolgung?match={tn}",
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={tn}",
}


def tracking_url(carrier: str, tracking_number: str) -> str:
    if not tracking_number:
        return ""
    template = CARRIER_TRACKING_URLS.get((carrier or "").lower())
    if not template:
        return ""
    return template.format(tn=tracking_number)


def _shop_brand_footer() -> str:
    return (
        "<hr style='border:none;border-top:1px solid #eee;margin:24px 0'>"
        "<p style='font-size:12px;color:#888;font-family:Arial,sans-serif'>"
        "OUDEH — Premium Laptops"
        "</p>"
    )


def _wrap(inner_html: str) -> str:
    return (
        "<div style='font-family:Arial,sans-serif;color:#222;max-width:560px;"
        "margin:0 auto;line-height:1.5'>"
        f"{inner_html}"
        f"{_shop_brand_footer()}"
        "</div>"
    )


def send_html(to_email: str, subject: str, body_html: str) -> None:
    """Send an HTML mail. Raises if SES rejects or no FROM is configured."""
    if not FROM_SOURCE:
        raise RuntimeError("SES_EMAIL_FROM is not configured")
    if not to_email:
        raise ValueError("recipient email is required")
    _client().send_email(
        Source=FROM_SOURCE,
        Destination={"ToAddresses": [to_email]},
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {"Html": {"Data": _wrap(body_html), "Charset": "UTF-8"}},
        },
    )


def send_html_with_pdf(
    to_email: str, subject: str, body_html: str,
    pdf_bytes: bytes, pdf_filename: str,
) -> None:
    """Send an HTML mail with a PDF attachment via SES SendRawEmail.

    SendEmail can't do attachments, so we have to assemble a MIME message
    by hand and ship it through SendRawEmail.
    """
    from email.mime.application import MIMEApplication
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText

    if not FROM_SOURCE:
        raise RuntimeError("SES_EMAIL_FROM is not configured")
    if not to_email:
        raise ValueError("recipient email is required")

    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = FROM_SOURCE
    msg["To"] = to_email

    body = MIMEMultipart("alternative")
    body.attach(MIMEText(_wrap(body_html), "html", "utf-8"))
    msg.attach(body)

    attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
    attachment.add_header("Content-Disposition", "attachment", filename=pdf_filename)
    msg.attach(attachment)

    _client().send_raw_email(
        Source=FROM_SOURCE,
        Destinations=[to_email],
        RawMessage={"Data": msg.as_string()},
    )


def shipped_email_html(
    customer_name: str,
    order_id: str,
    tracking_number: str,
    carrier: str,
    note: str,
) -> str:
    track_link = tracking_url(carrier, tracking_number)
    tracking_block = (
        f"<p><strong>Sendungsnummer:</strong> {esc(tracking_number)}<br>"
        f"<strong>Versanddienstleister:</strong> {esc(carrier or '–')}</p>"
    )
    if track_link:
        tracking_block += (
            f"<p><a href='{esc(track_link)}' "
            "style='display:inline-block;background:#111;color:#fff;padding:10px 18px;"
            "border-radius:6px;text-decoration:none;font-weight:600'>"
            "Sendung verfolgen</a></p>"
        )
    note_block = f"<p><em>{esc(note)}</em></p>" if note else ""
    return (
        f"<h2>Hallo {esc(customer_name or 'Kunde')},</h2>"
        f"<p>deine Bestellung <strong>#{esc(order_id)}</strong> ist soeben "
        "auf den Weg gebracht worden.</p>"
        f"{tracking_block}"
        f"{note_block}"
        "<p>Wir wünschen dir viel Freude mit deinem neuen Laptop.</p>"
    )


def delivered_email_html(customer_name: str, order_id: str, note: str) -> str:
    note_block = f"<p><em>{esc(note)}</em></p>" if note else ""
    return (
        f"<h2>Hallo {esc(customer_name or 'Kunde')},</h2>"
        f"<p>deine Bestellung <strong>#{esc(order_id)}</strong> wurde "
        "erfolgreich zugestellt.</p>"
        f"{note_block}"
        "<p>Wir würden uns über dein Feedback in deinem Kundenkonto freuen.</p>"
    )


def returned_email_html(customer_name: str, order_id: str, note: str) -> str:
    note_block = f"<p><em>{esc(note)}</em></p>" if note else ""
    return (
        f"<h2>Hallo {esc(customer_name or 'Kunde')},</h2>"
        f"<p>wir haben deine Rücksendung zur Bestellung "
        f"<strong>#{esc(order_id)}</strong> erhalten und bearbeiten sie nun.</p>"
        f"{note_block}"
        "<p>Eine Rückerstattung wird innerhalb der nächsten Werktage angestoßen.</p>"
    )


def admin_order_link(order_id: str) -> str:
    """Build a deep-link to the admin panel that auto-expands the given order.
    The admin component reads the `order` query param on init and expands the
    matching row, so the recipient lands directly on the right context."""
    frontend = os.environ.get("FRONTEND_DOMAIN", "").rstrip("/")
    if not frontend or not order_id:
        return ""
    return f"{frontend}/admin?order={order_id}"


def _open_in_admin_button(order_id: str) -> str:
    """A clearly-clickable CTA button leading to the order in the admin panel."""
    link = admin_order_link(order_id)
    if not link:
        return ""
    return (
        f"<p style='margin-top:18px'>"
        f"<a href='{esc(link)}' "
        "style='display:inline-block;background:#111;color:#fff;padding:10px 20px;"
        "border-radius:6px;text-decoration:none;font-weight:600;font-size:14px'>"
        "Im Admin-Panel öffnen</a></p>"
        f"<p style='font-size:12px;color:#888;margin-top:8px'>"
        "Falls der Button nicht funktioniert, kopiere diesen Link in deinen Browser:<br>"
        f"<span style='color:#444;word-break:break-all'>{esc(link)}</span></p>"
    )


def feedback_admin_email_html(
    order_id: str, customer_name: str, rating: int, comment: str
) -> str:
    stars = "★" * max(0, min(5, int(rating))) + "☆" * (5 - int(rating))
    comment_block = (
        f"<blockquote style='border-left:3px solid #ddd;margin:12px 0;"
        f"padding:8px 12px;color:#444'>{esc(comment)}</blockquote>"
        if comment
        else ""
    )
    return (
        f"<h2>Neues Feedback zu Bestellung #{esc(order_id)}</h2>"
        f"<p><strong>Kunde:</strong> {esc(customer_name or '–')}</p>"
        f"<p><strong>Bewertung:</strong> {stars} ({esc(rating)}/5)</p>"
        f"{comment_block}"
        f"{_open_in_admin_button(order_id)}"
    )


def note_admin_email_html(
    order_id: str, customer_name: str, customer_email: str, note: str
) -> str:
    """Notification when a customer creates or updates the free-form order note."""
    note_block = (
        f"<blockquote style='border-left:3px solid #f5b301;margin:12px 0;"
        f"padding:8px 12px;color:#444;background:#fff7d6'>{esc(note)}</blockquote>"
        if note
        else "<p><em>(Notiz wurde geleert.)</em></p>"
    )
    return (
        f"<h2>Neue Kunden-Notiz zu Bestellung #{esc(order_id)}</h2>"
        f"<p><strong>Kunde:</strong> {esc(customer_name or '–')}"
        + (f" &lt;{esc(customer_email)}&gt;" if customer_email else "")
        + "</p>"
        f"{note_block}"
        f"{_open_in_admin_button(order_id)}"
    )
