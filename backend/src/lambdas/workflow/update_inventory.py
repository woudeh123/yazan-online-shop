"""Step Function worker: Decrement product stock after order."""

import os
import boto3
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource("dynamodb")
products_table = dynamodb.Table(os.environ["PRODUCTS_TABLE"])


def handler(event, context):
    """Decrement stock for each ordered item using conditional writes."""
    payload = event.get("Payload", event)
    items = payload.get("items", [])
    updated = []

    for item in items:
        product_id = item["productId"]
        quantity = int(item["quantity"])

        try:
            products_table.update_item(
                Key={"id": product_id},
                UpdateExpression="SET stock = stock - :qty, updatedAt = :now",
                ConditionExpression=Attr("stock").gte(quantity),
                ExpressionAttributeValues={
                    ":qty": quantity,
                    ":now": payload.get("createdAt", ""),
                },
            )
            updated.append({"productId": product_id, "decremented": quantity})
        except dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
            raise Exception(
                f"Insufficient stock for product {product_id} "
                f"(requested {quantity})"
            )

    return {"updatedProducts": updated}
