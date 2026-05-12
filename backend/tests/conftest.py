"""Pytest fixtures.

All reusable test builders live in `tests/helpers.py`. This file holds only
*fixtures* — i.e. things that need pytest's setup/teardown lifecycle.

See /docs/testing/UNIT_TESTING.md for the full testing conventions.
"""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

# Re-export common helpers so legacy imports (`from tests.conftest import
# make_event`) keep working. New code should import from `tests.helpers`.
from tests.helpers import (  # noqa: F401
    decode_body,
    fake_http_response,
    fake_paypal_capture_response,
    fake_paypal_create_response,
    fake_paypal_get_order_response,
    fake_paypal_token_response,
    fake_sfn_execution,
    make_client_error,
    make_event,
    lambda_context,
    order_item,
    product_item,
    seed_order,
    seed_product,
    customer_payload,
)


# --------------------------------------------------------------------------- #
# Environment variables — applied to every test automatically.
#
# Several Lambda modules read env vars at *import time* (e.g. `AUDIT_TABLE` in
# `shared.audit`, `ORDER_WORKFLOW_ARN` in `orders.create_order`), so the env
# must be in place before the first import. `autouse=True` guarantees that.
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def aws_env(monkeypatch):
    """Deterministic env for every test. No real AWS / PayPal credentials."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCTS_TABLE", "test-products")
    monkeypatch.setenv("ORDERS_TABLE", "test-orders")
    monkeypatch.setenv("COUPONS_TABLE", "test-coupons")
    monkeypatch.setenv("AUDIT_TABLE", "test-audit")
    monkeypatch.setenv("PAYPAL_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("PAYPAL_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("PAYPAL_MODE", "sandbox")
    monkeypatch.setenv("FRONTEND_DOMAIN", "http://localhost:4200")
    monkeypatch.setenv("SES_EMAIL_FROM", "noreply@example.com")
    monkeypatch.setenv(
        "ORDER_WORKFLOW_ARN",
        "arn:aws:states:eu-central-1:123456789012:stateMachine:test-workflow",
    )


# --------------------------------------------------------------------------- #
# DynamoDB — moto-backed tables.
#
# The fixture creates the same tables that SAM provisions in production
# (matching key schema + GSI), so handlers can run unchanged.
# --------------------------------------------------------------------------- #
@pytest.fixture
def dynamodb_tables():
    """Spin up moto-backed Products + Orders tables; yield the resource."""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")

        dynamodb.create_table(
            TableName="test-products",
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        dynamodb.create_table(
            TableName="test-orders",
            KeySchema=[
                {"AttributeName": "userId", "KeyType": "HASH"},
                {"AttributeName": "orderId", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "userId", "AttributeType": "S"},
                {"AttributeName": "orderId", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "orderId-index",
                    "KeySchema": [
                        {"AttributeName": "orderId", "KeyType": "HASH"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        )

        yield dynamodb
