# Testing Conventions

Current state and the bar for new code.

## What exists

```
backend/tests/
├── conftest.py
├── unit/
│   ├── test_orders.py
│   ├── test_products.py
│   └── test_shared.py
└── integration/   ← empty
```

Frontend: no `.spec.ts` files committed.

## CI gate

`deploy-prod.yml` runs `cd backend && poetry run pytest tests/ -v` before deploying prod. If tests fail, prod doesn't deploy. **Don't disable this gate.**

`deploy-dev.yml` does **not** run tests (faster PR feedback). Treat dev as a smoke environment.

## Backend tests

### Tooling

- **pytest** + **moto** for AWS mocks.
- Dev deps in `pyproject.toml` `[tool.poetry.group.dev]`.

### Where things go

- One test file per Lambda group: `test_<group>.py`.
- Shared-layer helpers in `test_shared.py`.
- Integration tests (multi-Lambda, real-ish AWS via moto or aws-stepfunctions-local) go under `tests/integration/`.

### Pattern: handler test

```python
def test_create_order_happy_path(monkeypatch, orders_table, products_table):
    products_table.put_item(Item={"id": "p1", "name": "X", "price": Decimal("10"), "stock": 5})
    event = make_event(
        method="POST", path="/orders",
        body={"items": [{"id": "p1", "quantity": 1}], "customer": {...}, "paymentMethod": "paypal"},
        claims={"sub": "u1", "email": "u@example.com"},
    )
    response = handler(event, {})
    assert response["statusCode"] == 201
    assert "orderId" in json.loads(response["body"])
```

Use a helper in `conftest.py` (`make_event(...)`) to construct API GW v2 events with JWT claims.

### Pattern: validation errors

Iterate over a table:

```python
@pytest.mark.parametrize("body,err", [
    ({"items": []}, "at least one item"),
    ({"items": [{"id": "x"}]}, "customer object"),
])
def test_create_order_validation(body, err):
    assert handler(make_event(body=body), {})["statusCode"] == 400
```

### Mocking PayPal

- Patch `requests.post` / `requests.get` for the test scope.
- Pin response bodies to PayPal-shaped JSON.
- Never call the live PayPal API in tests, **even sandbox**.

### moto fixtures

Set in `conftest.py`:

```python
@pytest.fixture
def orders_table(monkeypatch):
    monkeypatch.setenv("ORDERS_TABLE", "test-orders")
    with mock_aws():
        ddb = boto3.resource("dynamodb")
        table = ddb.create_table(
            TableName="test-orders",
            KeySchema=[{"AttributeName": "userId", "KeyType": "HASH"},
                       {"AttributeName": "orderId", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "userId", "AttributeType": "S"},
                                  {"AttributeName": "orderId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield table
```

## Frontend tests (when adding them)

- **Tooling**: Karma + Jasmine (Angular default). Don't migrate to Jest/Vitest without explicit approval.
- **Services**: mock `HttpClient` via `HttpTestingController`, assert URLs + bodies.
- **Components**: `TestBed.createComponent`; stub services with plain classes; avoid full router setup unless necessary.

## End-to-end

Not yet wired. When adding:

- **Playwright** is the cheapest option for SPA + PayPal sandbox.
- Run against a deployed dev stack — Playwright in CI hitting `dev.shop.<domain>`.
- The golden path is: list → detail → add to cart → checkout (with sandbox PayPal account) → `/orders` shows the order.
- See [features/FEATURE_MATRIX.md](../features/FEATURE_MATRIX.md) for priorities.

## What "good coverage" looks like

We don't enforce a number. The shape we want:

- Every Tier 1 Lambda has a happy-path test and at least one validation-error test.
- `shared/*` has unit tests close to 80%.
- Step Functions workflow is exercised end-to-end at least once (mocked).

## Smoke test after deploy

Until automated E2E exists, do this manually after a prod deploy:

1. Visit `shop.<domain>`.
2. Add a product to cart.
3. Sign in as a test user (PayPal sandbox bypassed in dev; live in prod).
4. Proceed to checkout — at least to the PayPal button render.
5. (Prod) Place a €1 test order, refund it immediately via admin UI.

See [operations/deployment-checklist.md](../operations/deployment-checklist.md).

## Anti-patterns

- **Don't** call live AWS in tests.
- **Don't** call live PayPal (even sandbox) in tests.
- **Don't** rely on test ordering — every test sets up its own state.
- **Don't** mock the function under test — mock its collaborators.
- **Don't** silence flaky tests; fix them or delete them.
