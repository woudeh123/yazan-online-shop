"""Auth helpers — extract user info from API Gateway JWT authorizer claims."""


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


def get_user_groups(event: dict) -> list[str]:
    try:
        groups = event["requestContext"]["authorizer"]["jwt"]["claims"].get(
            "cognito:groups", ""
        )
        if isinstance(groups, str):
            return [g.strip() for g in groups.split(",") if g.strip()] if groups else []
        return list(groups)
    except (KeyError, TypeError):
        return []


def is_admin(event: dict) -> bool:
    return "admin" in get_user_groups(event)
