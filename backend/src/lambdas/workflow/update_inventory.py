"""Step Function worker: Decrement product stock after order."""

import os
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource("dynamodb")
products_table = dynamodb.Table(os.environ["PRODUCTS_TABLE"])
orders_table = dynamodb.Table(os.environ["ORDERS_TABLE"])


def _flag_order_for_refund(user_id, order_id, reason):
    """Mark the order so the admin can see it needs a manual refund."""
    if not user_id or not order_id:
        return
    try:
        orders_table.update_item(
            Key={"userId": user_id, "orderId": order_id},
            UpdateExpression=(
                "SET orderStatus = :s, inventoryError = :err, updatedAt = :now"
            ),
            ExpressionAttributeValues={
                ":s": "needs_refund_out_of_stock",
                ":err": reason,
                ":now": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception as e:
        print(f"Failed to flag order {order_id} for refund: {e}")


def handler(event, context):
    """Decrement stock for each ordered item using conditional writes."""
    payload = event.get("Payload", event)
    items = payload.get("items", [])
    user_id = payload.get("userId")
    order_id = payload.get("orderId")
    updated = []

    for item in items:
        product_id = item["productId"]
        quantity = int(item["quantity"])

        try:
            response = products_table.update_item(
                Key={"id": product_id},
                UpdateExpression="SET stock = stock - :qty, updatedAt = :now",
                ConditionExpression=Attr("stock").gte(quantity),
                ExpressionAttributeValues={
                    ":qty": quantity,
                    ":now": payload.get("createdAt", ""),
                },
                ReturnValues="UPDATED_NEW",
            )
            new_stock = int(response.get("Attributes", {}).get("stock", 0))
            entry = {"productId": product_id, "decremented": quantity}
            if new_stock <= 0:
                products_table.delete_item(Key={"id": product_id})
                entry["deleted"] = True
            updated.append(entry)
        except dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
            reason = (
                f"Insufficient stock for product {product_id} "
                f"(requested {quantity})"
            )
            # Payment was already captured upstream — flag the order so the
            # admin can refund the customer manually instead of losing the lead.
            _flag_order_for_refund(user_id, order_id, reason)
            raise Exception(reason)

    return {"updatedProducts": updated}
