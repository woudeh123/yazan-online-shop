"""DynamoDB table helpers."""

import os
import boto3

_dynamodb = None


def get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
    return _dynamodb


def get_products_table():
    table_name = os.environ["PRODUCTS_TABLE"]
    return get_dynamodb().Table(table_name)


def get_orders_table():
    table_name = os.environ["ORDERS_TABLE"]
    return get_dynamodb().Table(table_name)


def get_ad_spend_table():
    table_name = os.environ["AD_SPEND_TABLE"]
    return get_dynamodb().Table(table_name)


def get_goals_table():
    table_name = os.environ["GOALS_TABLE"]
    return get_dynamodb().Table(table_name)


def get_todos_table():
    table_name = os.environ["TODOS_TABLE"]
    return get_dynamodb().Table(table_name)


def get_tickets_table():
    table_name = os.environ["TICKETS_TABLE"]
    return get_dynamodb().Table(table_name)
