# Backend Conventions

Python 3.13, arm64 Lambdas, AWS SAM. Conventions are codified by example in `backend/src/lambdas/` + `backend/layers/shared/python/shared/`.

## Folder structure

```
backend/
├── template.yaml             ← entire infra in one file
├── template-iam.yaml         ← one-off OIDC role bootstrap
├── template-cert.yaml        ← us-east-1 ACM cert
├── samconfig.toml            ← deploy configs (dev / prod)
├── pyproject.toml            ← poetry — incl. dev deps for tests
├── poetry.lock
├── events/                   ← sample API GW events for `sam local invoke`
├── layers/
│   └── shared/
│       ├── requirements.txt  ← runtime deps for the layer
│       └── python/shared/    ← actual Python modules
├── src/lambdas/<group>/<name>.py
└── tests/
    ├── conftest.py
    ├── unit/
    └── integration/
```

## Module layout

Each Lambda file follows the same shape:

```python
"""<one-line purpose>.

<optional explanatory comment about edge cases / invariants>
"""

import os
from datetime import datetime, timezone
from decimal import Decimal

import boto3                              # only if you need a low-level client
from boto3.dynamodb.conditions import Key # only when querying GSIs

from shared.auth import get_user_id, is_admin
from shared.dynamodb import get_orders_table
from shared.response import error, parse_body, success
from shared.validation import ValidationError, require_str

# Module-level constants
MAX_NOTE_LEN = 500
ALLOWED_STATUSES = {"pending", "paid", "shipped", "delivered", "returned", "cancelled"}
ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "")  # via Globals.Function

# Module-level singletons (Lambda container reuse)
_sfn = None
def _step_functions():
    global _sfn
    if _sfn is None:
        _sfn = boto3.client("stepfunctions")
    return _sfn

# Helpers
def _validate_input(body):
    ...

def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)
    ...
```

## Imports order

1. stdlib (`os`, `json`, `datetime`, …).
2. Third-party (`boto3`, `requests`).
3. `shared.*` modules (always last group).

## Type hints

- Use them on shared helpers (`def discount_for(coupon: dict, subtotal) -> Decimal`).
- Optional inside handlers — argument types are `dict` for the event anyway.

## Decimal vs float

- DynamoDB **rejects** Python floats.
- Take incoming JSON via `parse_float=Decimal` if the value is going to DynamoDB:
  ```python
  payload = json.loads(json.dumps(raw), parse_float=Decimal)
  ```
- On the way out, use a `DecimalEncoder` to emit floats:
  ```python
  class DecimalEncoder(json.JSONEncoder):
      def default(self, o):
          if isinstance(o, Decimal):
              return float(o)
          return super().default(o)
  ```

## Always use shared helpers

| Need                    | Helper                                     |
| ----------------------- | ------------------------------------------ |
| Identity                | `shared.auth.get_user_id(event)` etc.       |
| Admin check             | `shared.auth.is_admin(event)`              |
| Response                | `shared.response.success / error / parse_body` |
| DDB tables              | `shared.dynamodb.get_*_table()`            |
| Validation              | `shared.validation.require_*` raising `ValidationError` |
| Coupons                 | `shared.coupons.normalize_code` / `fetch_coupon` / `coupon_is_active` / `discount_for` / `increment_usage` |
| Audit                   | `shared.audit.log(...)`                    |
| Mail                    | `shared.mail.send_html` / `send_html_with_pdf` + template builders |
| HTML escaping in mail   | `shared.mail.esc(value)`                   |

Do not duplicate logic that exists in the layer.

## Module-level boto3 singletons

```python
_dynamodb = None

def get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
    return _dynamodb
```

The Lambda container reuse pattern: lazy-init on first call, reused across warm invocations.

## Environment variable access

- Required vars: `os.environ["FOO"]` — fail loud on missing.
- Optional vars: `os.environ.get("FOO", "")` and check.
- Don't read env in the handler hot path — read at module top once.

## Error handling

- Validate at the boundary → raise `ValidationError` → catch once → `error(str(e), 400)`.
- DynamoDB conditional failures → caught explicitly (`ConditionalCheckFailedException`) and mapped to 409 or domain-specific behavior.
- External (PayPal) failures → 502.
- Anything else → catch generically, `print(...)` for log, return 500.
- Never silence an exception without logging it.

## DynamoDB writes

- Use `update_item` over `put_item` when the row may already exist — preserves untouched fields.
- Use `ConditionExpression` for invariants that **must** hold (`attribute_not_exists`, `stock >= qty`).
- Use `ExpressionAttributeValues` for every value (never f-string into the expression).
- Use `ExpressionAttributeNames` when an attribute name collides with a DynamoDB reserved word (`#total`, `#items`, `#comment`).

## Logging

- `print(...)` is fine — CloudWatch Logs captures stdout.
- Include enough context to identify the row: order id, user id, error message.
- Don't print PII you wouldn't want in logs (raw passwords, full card numbers — we don't have these anyway).

## Tests

- `pytest`, fixtures in `tests/conftest.py`.
- Use `moto` for AWS mocks (already in dev deps).
- Test the handler entry point, not internals.
- One test file per Lambda group (`test_orders.py`, `test_products.py`).
- Use `monkeypatch` for env vars; never mutate `os.environ` globally.

## Style

- We don't run `black` / `ruff` in CI today. Match the surrounding file's style.
- Line length ~100 is fine; long, descriptive variable names are preferred over abbreviations.
- Comments explain **why**, not what.
