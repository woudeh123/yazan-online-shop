# Backend Unit Tests

Structure mirrors the lambda domains:

```
unit/
├── auth/        # shared.auth — JWT claim extraction
├── coupons/     # shared.coupons (pure) + coupons.validate_coupon handler
├── orders/      # orders.create_order, orders.list_orders
├── payments/    # paypal.paypal_create, paypal.paypal_capture
├── products/    # admin-only guard on product CRUD
├── workflow/    # Step Function handlers (validate_payment, update_inventory, create_order_record)
└── utils/       # shared.validation, shared.response
```

## How to run

```bash
cd backend
poetry run pytest tests/unit -q
```

The suite is fully offline. See [/docs/UNIT_TEST_RULES.md](../../../docs/UNIT_TEST_RULES.md).

## Conventions

- One assertion concept per test.
- Test names spell out the scenario: `test_<unit>_<scenario>_<expected>`.
- DynamoDB → `moto` fixture `dynamodb_tables` from [conftest.py](../conftest.py).
- Boto3 clients (`sfn`, `ses`) → `unittest.mock.patch` on the module attribute.
- PayPal HTTP → `patch("<module>.requests")`; build fake `MagicMock` responses with `.json()` and `.raise_for_status()`.
- Cognito → backend never calls Cognito directly. Use `make_event(user_id=..., groups=[...])` from [conftest.py](../conftest.py).

The legacy flat files (`test_shared.py`, `test_orders.py`, `test_products.py`) are kept for now; new tests go into the domain folders.
