"""Shared test helpers.

Every helper here is **deterministic** — no clocks, no randoms, no network.
The whole unit suite is offline.

Conventions:
    - Mocking: prefer `mocker.patch(...)` over `unittest.mock.patch` so we
      get automatic cleanup and consistent assertion APIs.
    - Boto3 clients (sfn, ses, requests) → patch the module attribute
      (e.g. `paypal.paypal_capture.sfn`), never the global `boto3.client`.
    - DynamoDB → moto via the `dynamodb_tables` fixture from `conftest.py`.
    - Cognito → never called from the backend; use `make_event(user_id=...,
      groups=[...])` to forge the JWT claims that API Gateway would inject.

See /docs/testing/UNIT_TESTING.md for the full rationale.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

from botocore.exceptions import ClientError


# --------------------------------------------------------------------------- #
# Boto3 error builders
# --------------------------------------------------------------------------- #
def make_client_error(
    code: str,
    message: str = "",
    operation: str = "DynamoDB",
) -> ClientError:
    """Build a `botocore.exceptions.ClientError` with a specific code.

    Use this whenever you want to mock a DynamoDB / SES / S3 / SFN call
    into raising a typed AWS error — e.g.

        mocker.patch.object(
            table, "put_item",
            side_effect=make_client_error("ConditionalCheckFailedException"),
        )

    The default operation name covers the common DDB path; pass a
    different one for clarity if you're testing SES / S3.
    """
    return ClientError(
        {"Error": {"Code": code, "Message": message}},
        operation,
    )


# --------------------------------------------------------------------------- #
# API Gateway event builder
# --------------------------------------------------------------------------- #
def make_event(
    *,
    body: dict | None = None,
    path_params: dict | None = None,
    query_params: dict | None = None,
    user_id: str | None = None,
    email: str = "test@example.com",
    groups: list[str] | None = None,
    name: str | None = None,
    method: str = "POST",
    route_key: str | None = None,
) -> dict:
    """Build a synthetic API Gateway HTTP API v2 event.

    Args:
        body:          dict serialized to JSON in `event["body"]`.
        path_params:   dict for `event["pathParameters"]`.
        query_params:  dict for `event["queryStringParameters"]`.
        user_id:       if set, JWT claims include `sub` + `email`.
                       Omit to simulate an unauthenticated request —
                       handlers under test should return 401.
        groups:        injected as `cognito:groups` (joined by comma).
        name:          optional `name` claim (used by `submit_review`).
        method/route_key: shape `event.requestContext.http` so the
                       multi-route admin Lambdas can dispatch.
    """
    event: dict[str, Any] = {
        "headers": {"content-type": "application/json"},
        "requestContext": {"http": {"method": method.upper()}},
    }

    if route_key:
        event["routeKey"] = route_key

    if body is not None:
        event["body"] = json.dumps(body)

    if path_params is not None:
        event["pathParameters"] = path_params

    if query_params is not None:
        event["queryStringParameters"] = query_params

    if user_id is not None:
        claims: dict[str, Any] = {"sub": user_id, "email": email}
        if name is not None:
            claims["name"] = name
        if groups:
            # HTTP API JWT authorizer serializes `cognito:groups` as
            # comma-separated string (see shared.auth.get_user_groups).
            claims["cognito:groups"] = ",".join(groups)
        event["requestContext"]["authorizer"] = {"jwt": {"claims": claims}}

    return event


# --------------------------------------------------------------------------- #
# Lambda context
# --------------------------------------------------------------------------- #
def lambda_context(
    function_name: str = "test-fn",
    request_id: str = "test-req",
) -> MagicMock:
    """A minimal Lambda context object. Most handlers ignore it, but a few
    legacy paths read `context.aws_request_id` for logging."""
    ctx = MagicMock()
    ctx.function_name = function_name
    ctx.aws_request_id = request_id
    ctx.memory_limit_in_mb = 256
    ctx.invoked_function_arn = (
        f"arn:aws:lambda:eu-central-1:123456789012:function:{function_name}"
    )
    return ctx


# --------------------------------------------------------------------------- #
# DynamoDB item factories
# --------------------------------------------------------------------------- #
def product_item(**overrides) -> dict:
    """A complete `Products` row. Override any field via kwargs."""
    item: dict[str, Any] = {
        "id": "p1",
        "name": "Test Laptop",
        "price": Decimal("100.00"),
        "image": "https://example.com/img.jpg",
        "description": "Test product",
        "category": "Laptops",
        "stock": 5,
    }
    item.update(overrides)
    return item


def seed_product(table, **overrides) -> dict:
    """Put a product into the given moto-backed table; return the item."""
    item = product_item(**overrides)
    table.put_item(Item=item)
    return item


def order_item(**overrides) -> dict:
    """A complete `Orders` row at the `pending` stage of a PayPal flow.

    Lifecycle vocabulary: `pending → paid → shipped → delivered → returned`.
    """
    item: dict[str, Any] = {
        "userId": "user-1",
        "orderId": "order-1",
        "items": [],
        "customer": {"email": "buyer@example.com"},
        "userEmail": "buyer@example.com",
        "subtotal": Decimal("100"),
        "shipping": Decimal("0"),
        "total": Decimal("100"),
        "paymentMethod": "paypal",
        "paypalOrderId": "PP-123",
        "paymentStatus": "pending",
        "orderStatus": "pending",
        "createdAt": "2026-01-01T00:00:00Z",
    }
    item.update(overrides)
    return item


def seed_order(table, **overrides) -> dict:
    """Put an order into the given moto-backed table; return the item."""
    item = order_item(**overrides)
    table.put_item(Item=item)
    return item


def customer_payload(**overrides) -> dict:
    """A valid `customer` request payload. Override any field via kwargs."""
    payload: dict[str, Any] = {
        "name": "Max Mustermann",
        "email": "max@test.de",
        "street": "Musterstr. 1",
        "zip": "10115",
        "city": "Berlin",
    }
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------------- #
# HTTP response builders (PayPal)
# --------------------------------------------------------------------------- #
def fake_http_response(
    json_body: dict | None = None,
    status_code: int = 200,
) -> MagicMock:
    """A `requests.Response`-shaped mock for patching `<module>.requests`.

    Use:
        mock_requests = mocker.patch("paypal.paypal_capture.requests")
        mock_requests.post.return_value = fake_http_response({"id": "PP-1"})
    """
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body or {}
    resp.raise_for_status.return_value = None
    resp.text = json.dumps(json_body or {})
    return resp


def fake_paypal_create_response(order_id: str = "PP-CREATE-1") -> MagicMock:
    """Shape returned by PayPal `POST /v2/checkout/orders`."""
    return fake_http_response({"id": order_id, "status": "CREATED"})


def fake_paypal_capture_response(
    status: str = "COMPLETED",
    capture_id: str = "CAP-1",
) -> MagicMock:
    """Shape returned by PayPal `POST /v2/checkout/orders/{id}/capture`."""
    return fake_http_response(
        {
            "status": status,
            "purchase_units": [
                {"payments": {"captures": [{"id": capture_id}]}},
            ],
        }
    )


def fake_paypal_token_response(token: str = "test-access-token") -> MagicMock:
    """Shape returned by PayPal `POST /v1/oauth2/token`."""
    return fake_http_response({"access_token": token, "expires_in": 32200})


def fake_paypal_get_order_response(
    status: str = "COMPLETED",
    capture_id: str = "CAP-1",
) -> MagicMock:
    """Shape returned by PayPal `GET /v2/checkout/orders/{id}` — used by
    `workflow.validate_payment` to re-verify before recording the order."""
    return fake_http_response(
        {
            "status": status,
            "purchase_units": [
                {"payments": {"captures": [{"id": capture_id}]}},
            ],
        }
    )


# --------------------------------------------------------------------------- #
# Step Functions execution mock
# --------------------------------------------------------------------------- #
def fake_sfn_execution(
    status: str = "SUCCEEDED",
    output: dict | None = None,
    execution_arn: str = (
        "arn:aws:states:eu-central-1:123456789012:execution:test:order-1"
    ),
) -> dict:
    """Shape returned by `sfn.start_sync_execution`."""
    return {
        "executionArn": execution_arn,
        "status": status,
        "output": json.dumps(output or {}),
    }


# --------------------------------------------------------------------------- #
# Response decoding
# --------------------------------------------------------------------------- #
def decode_body(response: dict) -> Any:
    """Parse the JSON body of a Lambda response. Strict — raises on missing."""
    return json.loads(response["body"])
