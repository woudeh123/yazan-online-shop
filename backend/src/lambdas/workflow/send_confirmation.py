"""Step Function worker: Send order confirmation email via SES."""

import os
import boto3

ses = boto3.client("ses")
FROM_EMAIL = os.environ.get("SES_EMAIL_FROM", "")


def handler(event, context):
    """Send a confirmation email. Failure is non-fatal in the workflow."""
    payload = event.get("Payload", event)
    customer = payload.get("customer", {})
    to_email = customer.get("email")
    order_id = payload.get("orderId", "N/A")
    total = payload.get("total", 0)

    if not to_email or not FROM_EMAIL:
        return {"emailSent": False, "reason": "Missing email address"}

    ses.send_email(
        Source=FROM_EMAIL,
        Destination={"ToAddresses": [to_email]},
        Message={
            "Subject": {"Data": f"Order Confirmation - {order_id}"},
            "Body": {
                "Html": {
                    "Data": (
                        f"<h2>Thank you for your order!</h2>"
                        f"<p>Order ID: <strong>{order_id}</strong></p>"
                        f"<p>Total: <strong>€{total}</strong></p>"
                        f"<p>We will process your order shortly.</p>"
                    )
                }
            },
        },
    )

    return {"emailSent": True, "to": to_email}
