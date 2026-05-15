"""Customer endpoint: submit (or update) a single shop review.

One row per user (PK = userId), so calling this twice overwrites the previous
review — that's the intended UX, the customer can refine their rating later.
"""

import os
from datetime import datetime, timezone

from shared.auth import get_user_id, get_user_name
from shared.dynamodb import get_dynamodb
from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import sanitize_text

MAX_COMMENT_LEN = 1000
MAX_NAME_LEN = 80
SHOP_REVIEWS_TABLE = os.environ["SHOP_REVIEWS_TABLE"]


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    # Per-user limit so a customer can't spam edits to game review pagination.
    rl = enforce_default(event, bucket="review_submit", extra=user_id)
    if rl is not None:
        return rl

    body = parse_body(event) or {}

    try:
        rating = int(body.get("rating"))
    except (TypeError, ValueError):
        return error("rating must be an integer 1-5", 400)
    if rating < 1 or rating > 5:
        return error("rating must be between 1 and 5", 400)

    # `sanitize_text` strips null bytes / control chars but keeps newlines so
    # the customer can format multi-line reviews. HTML escaping happens at
    # render time on the frontend.
    comment = sanitize_text(body.get("comment"), max_len=MAX_COMMENT_LEN)
    if len(comment) > MAX_COMMENT_LEN:
        return error(f"comment may not exceed {MAX_COMMENT_LEN} characters", 400)

    # We trust the JWT-supplied name over a body field so a user can't post
    # under someone else's display name. Falls back to the email local part if
    # name wasn't set during sign-up.
    user_name = (get_user_name(event) or "").strip()[:MAX_NAME_LEN]
    if not user_name:
        user_name = "Kunde"

    now = datetime.now(timezone.utc).isoformat()
    table = get_dynamodb().Table(SHOP_REVIEWS_TABLE)
    # Preserve the original createdAt on updates so the review's age stays
    # accurate; only updatedAt advances when the customer edits their text.
    # `comment` is a DynamoDB reserved word, so it goes through an alias.
    try:
        table.update_item(
            Key={"userId": user_id},
            UpdateExpression=(
                "SET userName = :n, rating = :r, #comment = :c, "
                "updatedAt = :u, createdAt = if_not_exists(createdAt, :u)"
            ),
            ExpressionAttributeNames={"#comment": "comment"},
            ExpressionAttributeValues={
                ":n": user_name,
                ":r": rating,
                ":c": comment,
                ":u": now,
            },
        )
    except Exception as e:
        print(f"submit_review failed for {user_id}: {e}")
        return error("Failed to save review", 500)

    return success(
        {
            "userId": user_id,
            "userName": user_name,
            "rating": rating,
            "comment": comment,
            "updatedAt": now,
        },
        201,
    )
