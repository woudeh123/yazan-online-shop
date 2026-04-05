"""Tests for shared utilities."""

from shared.auth import get_user_id, get_user_email, get_user_groups, is_admin
from shared.response import success, error, parse_body

import json


def test_get_user_id():
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {"claims": {"sub": "user-123", "email": "test@test.de"}}
            }
        }
    }
    assert get_user_id(event) == "user-123"


def test_get_user_id_missing():
    assert get_user_id({}) is None
    assert get_user_id({"requestContext": {}}) is None


def test_get_user_email():
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {"claims": {"sub": "u1", "email": "max@test.de"}}
            }
        }
    }
    assert get_user_email(event) == "max@test.de"


def test_get_user_groups():
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {"claims": {"sub": "u1", "cognito:groups": "admin,editors"}}
            }
        }
    }
    assert get_user_groups(event) == ["admin", "editors"]


def test_get_user_groups_empty():
    event = {
        "requestContext": {
            "authorizer": {"jwt": {"claims": {"sub": "u1"}}}
        }
    }
    assert get_user_groups(event) == []


def test_is_admin_true():
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {"claims": {"sub": "u1", "cognito:groups": "admin"}}
            }
        }
    }
    assert is_admin(event) is True


def test_is_admin_false():
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {"claims": {"sub": "u1", "cognito:groups": "users"}}
            }
        }
    }
    assert is_admin(event) is False


def test_success_response():
    result = success({"key": "value"})
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body == {"key": "value"}


def test_success_response_custom_status():
    result = success({"created": True}, 201)
    assert result["statusCode"] == 201


def test_error_response():
    result = error("Something went wrong", 400)
    assert result["statusCode"] == 400
    body = json.loads(result["body"])
    assert body == {"error": "Something went wrong"}


def test_parse_body_string():
    event = {"body": '{"name": "test"}'}
    result = parse_body(event)
    assert result == {"name": "test"}


def test_parse_body_none():
    assert parse_body({}) is None
    assert parse_body({"body": None}) is None
