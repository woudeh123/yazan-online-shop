"""Unit tests for shared.response — API Gateway response helpers."""

import json

from shared.response import success, error, parse_body


class TestSuccess:
    def test_default_200(self):
        r = success({"ok": True})
        assert r["statusCode"] == 200
        assert json.loads(r["body"]) == {"ok": True}
        assert r["headers"]["Content-Type"] == "application/json"

    def test_custom_status(self):
        assert success({"id": 1}, 201)["statusCode"] == 201

    def test_serializes_list(self):
        assert json.loads(success([1, 2, 3])["body"]) == [1, 2, 3]


class TestError:
    def test_default_400(self):
        r = error("bad input")
        assert r["statusCode"] == 400
        assert json.loads(r["body"]) == {"error": "bad input"}

    def test_custom_status(self):
        assert error("nope", 401)["statusCode"] == 401


class TestParseBody:
    def test_string_body(self):
        assert parse_body({"body": '{"a": 1}'}) == {"a": 1}

    def test_dict_body_passes_through(self):
        assert parse_body({"body": {"a": 1}}) == {"a": 1}

    def test_missing_body(self):
        assert parse_body({}) is None
        assert parse_body({"body": None}) is None
