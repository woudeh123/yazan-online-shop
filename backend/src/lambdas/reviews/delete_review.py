"""Admin endpoint: delete a customer's shop review (moderation tool)."""

import os

from shared.audit import log as audit_log
from shared.auth import get_user_email, get_user_id, is_admin
from shared.dynamodb import get_dynamodb
from shared.response import error, success

SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    target_user_id = (event.get("pathParameters") or {}).get("userId", "").strip()
    if not target_user_id:
        return error("userId is required")

    table = get_dynamodb().Table(SHOP_REVIEWS_TABLE)
    table.delete_item(Key={"userId": target_user_id})

    audit_log(
        actor_user_id=get_user_id(event) or "",
        actor_email=get_user_email(event),
        action="review.delete",
        target_type="review",
        target_id=target_user_id,
    )

    return success({"userId": target_user_id, "deleted": True})
