"""Admin endpoint: read the audit log, newest first."""

import json
import os
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_dynamodb
from shared.response import error, success

AUDIT_TABLE = os.environ["AUDIT_TABLE"]
MAX_ENTRIES = 200


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    # For low-volume admin actions, scan + sort is fine. If usage grows
    # past ~10k entries, add a GSI on createdAt and switch to query-by-day.
    items = get_dynamodb().Table(AUDIT_TABLE).scan().get("Items", [])
    items.sort(key=lambda i: i.get("createdAt", ""), reverse=True)
    return success(json.loads(json.dumps(items[:MAX_ENTRIES], cls=_DecimalEncoder)))
