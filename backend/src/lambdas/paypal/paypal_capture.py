"""Capture a PayPal order after user approval."""

import json
import os
from datetime import datetime, timezone
from decimal import Decimal

import boto3
import requests
from boto3.dynamodb.conditions import Key

from shared.auth import get_user_id
from shared.dynamodb import get_orders_table
from shared.response import error, parse_body, success

sfn = boto3.client("stepfunctions")
ORDER_WORKFLOW_ARN = os.environ.get("ORDER_WORKFLOW_ARN", "")


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def _get_paypal_base_url():
    mode = os.environ.get("PAYPAL_MODE", "sandbox")
    if mode == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


def _get_paypal_access_token():
    client_id = os.environ["PAYPAL_CLIENT_ID"]
    client_secret = os.environ["PAYPAL_CLIENT_SECRET"]
    base_url = _get_paypal_base_url()

    resp = requests.post(
        f"{base_url}/v1/oauth2/token",
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    order_id = body.get("orderId")
    paypal_order_id = body.get("paypalOrderId")

    if not order_id or not paypal_order_id:
        return error("orderId and paypalOrderId are required")
    if not isinstance(order_id, str) or not isinstance(paypal_order_id, str):
        return error("orderId and paypalOrderId must be strings", 400)
    if len(order_id) > 64 or len(paypal_order_id) > 64:
        return error("orderId / paypalOrderId too long", 400)

    # Verify order belongs to user
    orders_table = get_orders_table()
    result = orders_table.get_item(Key={"userId": user_id, "orderId": order_id})
    db_order = result.get("Item")

    if not db_order:
        return error("Order not found", 404)

    if db_order.get("paypalOrderId") != paypal_order_id:
        return error("PayPal order ID mismatch", 400)

    if db_order.get("paymentStatus") == "completed":
        return error("Order already captured", 400)

    # Capture PayPal order
    try:
        access_token = _get_paypal_access_token()
        base_url = _get_paypal_base_url()

        resp = requests.post(
            f"{base_url}/v2/checkout/orders/{paypal_order_id}/capture",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            timeout=15,
        )
        resp.raise_for_status()
        capture_data = resp.json()

        capture_status = capture_data.get("status", "UNKNOWN")
        now = datetime.now(timezone.utc).isoformat()

        if capture_status == "COMPLETED":
            payment_status = "completed"
            order_status = "paid"
        else:
            payment_status = "pending"
            order_status = "pending"

        # Extract capture ID for reference
        capture_id = None
        try:
            captures = capture_data["purchase_units"][0]["payments"]["captures"]
            if captures:
                capture_id = captures[0]["id"]
        except (KeyError, IndexError):
            pass

        orders_table.update_item(
            Key={"userId": user_id, "orderId": order_id},
            UpdateExpression="SET paymentStatus = :ps, orderStatus = :os, paypalCaptureId = :cid, paypalCaptureStatus = :cs, updatedAt = :now",
            ExpressionAttributeValues={
                ":ps": payment_status,
                ":os": order_status,
                ":cid": capture_id or "unknown",
                ":cs": capture_status,
                ":now": now,
            },
        )

        if capture_status == "COMPLETED" and ORDER_WORKFLOW_ARN:
            workflow_input = {
                "orderId": order_id,
                "userId": user_id,
                "items": db_order.get("items", []),
                "customer": db_order.get("customer", {}),
                "subtotal": db_order.get("subtotal", 0),
                "shipping": db_order.get("shipping", 0),
                "total": db_order.get("total", 0),
                "paymentMethod": "paypal",
                "paypalOrderId": paypal_order_id,
                "paypalCaptureId": capture_id,
                "paypalCaptureStatus": capture_status,
                "userEmail": db_order.get("userEmail", ""),
                "createdAt": db_order.get("createdAt", now),
            }
            try:
                sfn.start_execution(
                    stateMachineArn=ORDER_WORKFLOW_ARN,
                    name=f"paypal-{order_id}",
                    input=json.dumps(workflow_input, cls=_DecimalEncoder),
                )
            except Exception as e:
                print(f"Failed to start order workflow for {order_id}: {e}")

        return success(
            {
                "orderId": order_id,
                "paymentStatus": payment_status,
                "orderStatus": order_status,
                "captureStatus": capture_status,
            }
        )
    except requests.exceptions.RequestException as e:
        print(f"PayPal capture error: {e}")
        return error("Failed to capture PayPal payment", 502)
    except Exception as e:
        print(f"Unexpected error: {e}")
        return error("Internal server error", 500)
