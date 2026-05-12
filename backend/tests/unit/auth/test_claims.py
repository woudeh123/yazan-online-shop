"""Unit tests for `shared.auth` — JWT claim extraction.

The HTTP API JWT authorizer puts claims at:
    event.requestContext.authorizer.jwt.claims

These helpers are the **only** place where claim parsing happens in the
backend (handlers never re-parse the token), so the correctness of this
module gates every authenticated endpoint.
"""

from __future__ import annotations

import pytest

from shared.auth import (
    get_user_email,
    get_user_groups,
    get_user_id,
    get_user_name,
    is_admin,
)


def _event(claims: dict) -> dict:
    """Wrap a `claims` dict in the API Gateway v2 envelope."""
    return {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}


# =========================================================================
# get_user_id
# =========================================================================
@pytest.mark.unit
@pytest.mark.auth
def test_get_user_id_returns_sub_when_present():
    """
    Why: handlers key DDB rows on `sub`. If parsing breaks, every
    authenticated write goes to the wrong partition.
    """
    # Arrange
    event = _event({"sub": "user-123"})

    # Act
    result = get_user_id(event)

    # Assert
    assert result == "user-123"


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_id_returns_none_on_empty_event():
    """
    Why: defensive null-safety - handlers map a missing `sub` to 401.
    A regression here would surface as 500 instead of 401.
    """
    # Arrange / Act / Assert
    assert get_user_id({}) is None


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_id_returns_none_when_claims_missing():
    """
    Why: partial event shapes (gateway misconfig, local dev) must not
    raise - they must return None so the handler 401s.
    """
    # Arrange
    event = {"requestContext": {"authorizer": {}}}

    # Act / Assert
    assert get_user_id(event) is None


# =========================================================================
# get_user_groups
# =========================================================================
@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_parses_comma_separated_string():
    """
    Why: the default HTTP API JWT authorizer serializes
    `cognito:groups` as a comma-separated string.
    """
    # Arrange
    event = _event({"cognito:groups": "admin,editors"})

    # Act
    result = get_user_groups(event)

    # Assert
    assert result == ["admin", "editors"]


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_parses_single_group_string():
    """
    Why: single-group strings have no comma - the parser must still
    return a one-element list.
    """
    # Arrange / Act
    result = get_user_groups(_event({"cognito:groups": "admin"}))

    # Assert
    assert result == ["admin"]


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_returns_empty_when_missing():
    """
    Why: users not in any group must yield `[]`, not crash. Drives
    the default-deny path on admin routes.
    """
    # Arrange / Act / Assert
    assert get_user_groups(_event({})) == []


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_returns_empty_for_empty_string():
    """
    Why: Cognito may pass an empty string instead of omitting the
    claim entirely - must be treated as "no groups".
    """
    # Arrange / Act / Assert
    assert get_user_groups(_event({"cognito:groups": ""})) == []


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_parses_json_array_string():
    """
    Why: some gateway configurations emit the claim as a JSON array
    string (`["admin","users"]`). The parser must accept it.
    """
    # Arrange
    event = _event({"cognito:groups": '["admin","users"]'})

    # Act
    result = get_user_groups(event)

    # Assert
    assert result == ["admin", "users"]


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_parses_unquoted_bracketed_string():
    """
    Why: HTTP API JWT authorizer sometimes emits `[admin,users]`
    without quotes - must be parsed identically to the quoted form.
    """
    # Arrange / Act
    result = get_user_groups(_event({"cognito:groups": "[admin,users]"}))

    # Assert
    assert result == ["admin", "users"]


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_groups_accepts_actual_list():
    """
    Why: tests + future authorizer versions may pass a real list -
    parser must short-circuit gracefully.
    """
    # Arrange / Act
    result = get_user_groups(_event({"cognito:groups": ["admin", "users"]}))

    # Assert
    assert result == ["admin", "users"]


# =========================================================================
# is_admin
# =========================================================================
@pytest.mark.unit
@pytest.mark.auth
def test_is_admin_true_when_admin_group_present():
    """
    Why: gates every admin-only route. False-positive = privilege
    escalation; false-negative = locked-out admin.
    """
    # Arrange / Act / Assert
    assert is_admin(_event({"cognito:groups": "admin"})) is True


@pytest.mark.unit
@pytest.mark.auth
def test_is_admin_false_when_only_other_groups():
    """Why: membership in `users` must never imply admin."""
    # Arrange / Act / Assert
    assert is_admin(_event({"cognito:groups": "users"})) is False


@pytest.mark.unit
@pytest.mark.auth
def test_is_admin_false_when_no_groups():
    """Why: missing `cognito:groups` must default to non-admin."""
    # Arrange / Act / Assert
    assert is_admin(_event({})) is False


# =========================================================================
# get_user_email / get_user_name
# =========================================================================
@pytest.mark.unit
@pytest.mark.auth
def test_get_user_email_returns_claim():
    """
    Why: emails are used as SES recipients on confirmation flows. A
    regression here delivers email to the wrong customer.
    """
    # Arrange / Act / Assert
    assert get_user_email(_event({"email": "a@b.de"})) == "a@b.de"


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_email_returns_none_on_empty_event():
    """Why: missing email must yield None, not raise."""
    # Arrange / Act / Assert
    assert get_user_email({}) is None


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_name_returns_claim():
    """Why: used by `submit_review` for the displayed reviewer name."""
    # Arrange / Act / Assert
    assert get_user_name(_event({"name": "Max"})) == "Max"


@pytest.mark.unit
@pytest.mark.auth
def test_get_user_name_returns_none_when_not_set():
    """
    Why: `name` is optional at sign-up. Missing -> None so the caller
    can fall back to a default ("Kunde" in submit_review).
    """
    # Arrange / Act / Assert
    assert get_user_name(_event({})) is None
