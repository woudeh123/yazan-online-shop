"""Shared test fixtures."""

import os
import pytest
import boto3
from moto import mock_aws


@pytest.fixture(autouse=True)
def aws_env(monkeypatch):
    """Set AWS environment variables for testing."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCTS_TABLE", "test-products")
    monkeypatch.setenv("ORDERS_TABLE", "test-orders")
    monkeypatch.setenv("PAYPAL_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("PAYPAL_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("PAYPAL_MODE", "sandbox")
    monkeypatch.setenv("FRONTEND_DOMAIN", "http://localhost:4200")
    monkeypatch.setenv("ORDER_WORKFLOW_ARN", "arn:aws:states:eu-central-1:123456789012:stateMachine:test-workflow")


@pytest.fixture
def dynamodb_tables():
    """Create mock DynamoDB tables."""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")

        # Products table
        dynamodb.create_table(
            TableName="test-products",
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )

        # Orders table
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
                    "KeySchema": [{"AttributeName": "orderId", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        )

        yield dynamodb


def make_event(body=None, path_params=None, user_id=None, groups=None):
    """Build a mock API Gateway event."""
    event = {
        "headers": {"content-type": "application/json"},
        "requestContext": {},
    }

    if body:
        import json
        event["body"] = json.dumps(body)

    if path_params:
        event["pathParameters"] = path_params

    if user_id:
        event["requestContext"]["authorizer"] = {
            "jwt": {
                "claims": {
                    "sub": user_id,
                    "email": "test@example.com",
                }
            }
        }
        if groups:
            event["requestContext"]["authorizer"]["jwt"]["claims"]["cognito:groups"] = ",".join(groups)

    return event
