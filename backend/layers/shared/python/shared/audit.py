"""Append-only audit log for admin actions.

Every admin mutation (status change, refund, coupon CRUD, review delete,
newsletter export, …) writes one row here so we can answer "who did what when"
without spelunking through CloudWatch.

Best-effort: a failed audit write must NOT fail the underlying action — the
business operation is the source of truth. Audit is observability.
"""

import os
import uuid
from datetime import datetime, timezone

from shared.dynamodb import get_dynamodb

AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "")


def log(actor_user_id: str, actor_email: str | None,
        action: str, target_type: str, target_id: str,
        details: dict | None = None) -> None:
    """Write a single audit entry. Swallows all errors."""
    if not AUDIT_TABLE:
        return
    try:
        item = {
            "logId": str(uuid.uuid4()),
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "actorUserId": actor_user_id or "unknown",
            "actorEmail": actor_email or "",
            "action": action,
            "targetType": target_type,
            "targetId": target_id or "",
        }
        if details:
            # DynamoDB rejects empty strings inside maps — strip them.
            item["details"] = {k: v for k, v in details.items() if v not in (None, "")}
        get_dynamodb().Table(AUDIT_TABLE).put_item(Item=item)
    except Exception as e:
        # Never raise — just log so we know audit pipeline is broken.
        print(f"audit log failed (action={action}, target={target_id}): {e}")
