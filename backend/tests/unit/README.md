# Backend Unit Tests

Layout mirrors the Lambda domains:

```
unit/
├── auth/        # shared.auth — JWT claim extraction
├── coupons/     # shared.coupons (pure) + coupons.validate_coupon handler
├── orders/      # orders.create_order, orders.list_orders
├── payments/    # paypal.paypal_create, paypal.paypal_capture
├── products/    # products.* — CRUD happy paths + admin gates
├── utils/       # shared.response, shared.validation
└── workflow/    # Step Functions workers
                #   (validate_payment, update_inventory, create_order_record)
```

## How to run

```bash
cd backend
poetry run pytest tests/unit -q              # everything
poetry run pytest -m "unit and not slow"     # fast subset
poetry run pytest -m payments                # one domain
poetry run pytest -m "auth or shared"        # boolean expressions
```

The suite is fully **offline** — no live AWS, no live PayPal.

## Conventions

- One concept per test. Test names spell out the scenario.
- AAA structure with explicit `# Arrange` / `# Act` / `# Assert` markers.
- Every test has a docstring explaining **why** it exists.
- Every test has `@pytest.mark.unit` plus a domain marker (`auth`, `payments`, ...).
- Mocking: prefer `mocker.patch(...)` from `pytest-mock` over
  `unittest.mock.patch`. Shared mock builders live in
  [`tests/helpers.py`](../helpers.py).
- DynamoDB: use the moto `dynamodb_tables` fixture from
  [`tests/conftest.py`](../conftest.py). For workers that read tables at
  import time, set up the table inside `@mock_aws` then `importlib.reload`.
- Boto3 clients (`sfn`, `ses`, S3) → patch the **module attribute**
  (`paypal.paypal_capture.sfn`), never the global `boto3.client`.
- PayPal HTTP → `mocker.patch("<module>.requests")`. Build fake
  responses with `fake_paypal_*` helpers in `tests/helpers.py`.
- Cognito → the backend never calls Cognito. Use
  `make_event(user_id=..., groups=[...])` to forge the JWT claims that
  API Gateway would inject.

Full rationale: [/docs/testing/UNIT_TESTING.md](../../../docs/testing/UNIT_TESTING.md).
