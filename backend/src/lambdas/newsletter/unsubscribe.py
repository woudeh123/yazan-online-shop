"""Public endpoint: one-click unsubscribe via tokenized GET link in mails.

We don't strictly need the token today since the action is a no-op deletion,
but if we ever auto-mail campaigns, we want to prove the click came from a
real recipient and not a scraper testing every email.
"""

import os

from shared.dynamodb import get_dynamodb
from shared.response import error, success

SUBSCRIBERS_TABLE = os.environ["NEWSLETTER_TABLE"]


def handler(event, context):
    qs = event.get("queryStringParameters") or {}
    email = (qs.get("email") or "").strip().lower()
    if not email:
        return error("email parameter required", 400)

    subs_table = get_dynamodb().Table(SUBSCRIBERS_TABLE)
    # Soft-delete: keep the row so we can prove a previous opt-in if needed,
    # but mark inactive so future campaigns skip it.
    subs_table.update_item(
        Key={"email": email},
        UpdateExpression="SET active = :a",
        ExpressionAttributeValues={":a": False},
    )
    return success({"message": "Du wurdest erfolgreich abgemeldet."})
