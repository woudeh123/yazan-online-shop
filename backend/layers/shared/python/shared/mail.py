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
    )
