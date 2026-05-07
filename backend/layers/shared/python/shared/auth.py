"""Auth helpers — extract user info from API Gateway JWT authorizer claims."""

import json


def get_user_id(event: dict) -> str | None:
    """Extract the Cognito sub (user ID) from the request context."""
    try:
        return event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    except (KeyError, TypeError):
        return None


def get_user_email(event: dict) -> str | None:
    try:
        return event["requestContext"]["authorizer"]["jwt"]["claims"]["email"]
    except (KeyError, TypeError):
        return None


def get_user_name(event: dict) -> str | None:
    """Display name from the Cognito 'name' attribute (set at sign-up)."""
    try:
        return event["requestContext"]["authorizer"]["jwt"]["claims"].get("name")
    except (KeyError, TypeError):
        return None


def get_user_groups(event: dict) -> list[str]:
    try:
        groups = event["requestContext"]["authorizer"]["jwt"]["claims"].get(
            "cognito:groups", ""
        )
    except (KeyError, TypeError):
        return []

    if not groups:
        return []

    # Already a proper list (shouldn't happen with HTTP API JWT authorizer, but safe)
    if isinstance(groups, (list, tuple)):
        return [str(g).strip() for g in groups if str(g).strip()]

    groups_str = str(groups).strip()

    # API Gateway may serialize the JSON array as-is: ["admin"] or ["admin","users"]
    if groups_str.startswith("["):
        try:
            parsed = json.loads(groups_str)
            if isinstance(parsed, list):
                return [str(g).strip() for g in parsed if str(g).strip()]
        except (json.JSONDecodeError, ValueError):
            # HTTP API JWT authorizer often passes [admin] without quotes —
            # strip brackets and split by comma
            stripped = groups_str.strip("[]")
            return [g.strip() for g in stripped.split(",") if g.strip()]

    # Standard case: comma-separated string "admin" or "admin,users"
    return [g.strip() for g in groups_str.split(",") if g.strip()]


def is_admin(event: dict) -> bool:
    groups = get_user_groups(event)
    print(f"[auth] cognito:groups resolved to: {groups}")
    return "admin" in groups
