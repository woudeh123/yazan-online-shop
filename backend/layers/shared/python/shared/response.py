"""HTTP response helpers for API Gateway Lambda proxy integration."""

import json

_HEADERS = {"Content-Type": "application/json"}


def success(body: dict | list, status_code: int = 200) -> dict:
    return {
        "statusCode": status_code,
        "headers": _HEADERS,
        "body": json.dumps(body),
    }


def error(message: str, status_code: int = 400) -> dict:
    return {
        "statusCode": status_code,
        "headers": _HEADERS,
        "body": json.dumps({"error": message}),
    }


def parse_body(event: dict) -> dict | None:
    body = event.get("body")
    if not body:
        return None
    if isinstance(body, str):
        return json.loads(body)
    return body
