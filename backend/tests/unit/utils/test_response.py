"""Unit tests for `shared.response` - API Gateway response helpers.

`success` / `error` / `parse_body` are called by every Lambda. A regression
here changes the response shape for the entire API surface, so the suite
is exhaustive on purpose.
"""

from __future__ import annotations

import json

import pytest

from shared.response import error, parse_body, success


# =========================================================================
# success(body, status_code)
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_success_returns_200_with_json_body_by_default():
    """
    Why: default status code for success responses is 200. Every
    handler relies on this default - changing it would shift status
    codes across the entire API.
    """
    # Arrange
    body = {"ok": True}

    # Act
    response = success(body)

    # Assert
    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"ok": True}
    assert response["headers"]["Content-Type"] == "application/json"


@pytest.mark.unit
@pytest.mark.shared
def test_success_supports_custom_status_code():
    """
    Why: handlers that create resources return 201. The helper must
    forward an explicit status code unchanged.
    """
    # Arrange / Act
    response = success({"id": 1}, status_code=201)

    # Assert
    assert response["statusCode"] == 201


@pytest.mark.unit
@pytest.mark.shared
def test_success_serializes_list_bodies():
    """
    Why: list endpoints (`/products`, `/orders`) hand a list of items
    to `success`. The helper must JSON-serialize it intact.
    """
    # Arrange / Act
    response = success([1, 2, 3])

    # Assert
    assert json.loads(response["body"]) == [1, 2, 3]


# =========================================================================
# error(message, status_code)
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_error_returns_400_by_default():
    """
    Why: validation failures use the default 400. The body shape
    `{"error": "..."}` is what the SPA's error handler reads.
    """
    # Arrange / Act
    response = error("bad input")

    # Assert
    assert response["statusCode"] == 400
    assert json.loads(response["body"]) == {"error": "bad input"}


@pytest.mark.unit
@pytest.mark.shared
def test_error_supports_custom_status_code():
    """Why: 401/403/404/409/500/502 all reuse this helper."""
    # Arrange / Act
    response = error("nope", status_code=401)

    # Assert
    assert response["statusCode"] == 401


# =========================================================================
# parse_body(event)
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_parse_body_decodes_string_body():
    """
    Why: API Gateway always passes the body as a JSON-encoded string.
    The helper must decode it for the handler.
    """
    # Arrange
    event = {"body": '{"a": 1}'}

    # Act / Assert
    assert parse_body(event) == {"a": 1}


@pytest.mark.unit
@pytest.mark.shared
def test_parse_body_passes_through_dict_body():
    """
    Why: `sam local start-api` and some tests pass dict bodies
    directly. The helper must short-circuit instead of re-decoding.
    """
    # Arrange
    event = {"body": {"a": 1}}

    # Act / Assert
    assert parse_body(event) == {"a": 1}


@pytest.mark.unit
@pytest.mark.shared
def test_parse_body_returns_none_when_body_missing():
    """
    Why: GET requests have no body. The helper must yield None so
    handlers can use a falsy check (`if not body: ...`).
    """
    # Arrange / Act / Assert
    assert parse_body({}) is None
    assert parse_body({"body": None}) is None
