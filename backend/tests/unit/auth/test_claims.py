"""Unit tests for shared.auth — pure functions over the API Gateway JWT claim shape."""

from shared.auth import get_user_id, get_user_email, get_user_groups, get_user_name, is_admin


def _event(claims: dict) -> dict:
    return {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}


class TestGetUserId:
    def test_returns_sub_when_present(self):
        assert get_user_id(_event({"sub": "user-123"})) == "user-123"

    def test_returns_none_when_event_empty(self):
        assert get_user_id({}) is None

    def test_returns_none_when_claims_missing(self):
        assert get_user_id({"requestContext": {"authorizer": {}}}) is None


class TestGetUserGroups:
    def test_comma_separated_string(self):
        assert get_user_groups(_event({"cognito:groups": "admin,editors"})) == ["admin", "editors"]

    def test_single_group_string(self):
        assert get_user_groups(_event({"cognito:groups": "admin"})) == ["admin"]

    def test_missing_groups_returns_empty(self):
        assert get_user_groups(_event({})) == []

    def test_empty_string_returns_empty(self):
        assert get_user_groups(_event({"cognito:groups": ""})) == []

    def test_json_array_string(self):
        assert get_user_groups(_event({"cognito:groups": '["admin","users"]'})) == ["admin", "users"]

    def test_unquoted_bracketed_string(self):
        # HTTP API JWT authorizer emits [admin,users] without quotes
        assert get_user_groups(_event({"cognito:groups": "[admin,users]"})) == ["admin", "users"]

    def test_real_list(self):
        assert get_user_groups(_event({"cognito:groups": ["admin", "users"]})) == ["admin", "users"]


class TestIsAdmin:
    def test_admin_group_present(self):
        assert is_admin(_event({"cognito:groups": "admin"})) is True

    def test_admin_group_absent(self):
        assert is_admin(_event({"cognito:groups": "users"})) is False

    def test_no_groups_at_all(self):
        assert is_admin(_event({})) is False


class TestEmailAndName:
    def test_email(self):
        assert get_user_email(_event({"email": "a@b.de"})) == "a@b.de"

    def test_email_missing(self):
        assert get_user_email({}) is None

    def test_name_present(self):
        assert get_user_name(_event({"name": "Max"})) == "Max"

    def test_name_optional(self):
        assert get_user_name(_event({})) is None
