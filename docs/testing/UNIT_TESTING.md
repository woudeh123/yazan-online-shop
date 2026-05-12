# Unit Testing Conventions

The reference style for **all** unit tests in this repo. Pin this once,
follow it everywhere - inconsistencies cost more than the wins of any
local cleverness.

## Stack

- **pytest** + **pytest-mock** (for the `mocker` fixture).
- **moto** for DynamoDB mocking.
- No live AWS. No live PayPal. The whole suite is offline.

## Layout

```
backend/tests/
├── conftest.py            # autouse env + dynamodb_tables fixture
├── helpers.py             # reusable test builders (see below)
├── unit/
│   ├── auth/              # shared.auth (JWT claims)
│   ├── coupons/           # shared.coupons + coupons.validate_coupon
│   ├── orders/            # orders.create_order, list_orders
│   ├── payments/          # paypal.paypal_create, paypal_capture
│   ├── products/          # products.* CRUD + admin gates
│   ├── utils/             # shared.response, shared.validation
│   └── workflow/          # Step Functions worker Lambdas
└── integration/           # reserved for end-to-end (currently empty)
```

Each domain folder mirrors a `backend/src/lambdas/<group>/` folder.
Adding a new Lambda → add the matching test file under the matching
domain folder. No top-level flat files.

## Test structure (the only acceptable shape)

```python
@pytest.mark.unit
@pytest.mark.<domain>
def test_descriptive_behavior_name(mocker, dynamodb_tables):
    """
    Why: one paragraph explaining the business reason for the test.
    Include the failure mode (what breaks if this regresses).
    """
    # Arrange
    seed_product(dynamodb_tables.Table("test-products"))
    mock_sfn = mocker.patch("orders.create_order.sfn")
    mock_sfn.start_sync_execution.return_value = fake_sfn_execution()

    # Act
    response = handler(make_event(...), None)

    # Assert
    assert response["statusCode"] == 201
    assert decode_body(response)["total"] == 500.0
    assert mock_sfn.start_sync_execution.call_count == 1
```

Hard rules:

- **One concept per test.** If you need a second `# Act` block, write a
  second test.
- **Test name spells out the scenario**:
  `test_<unit>_<scenario>_<expected_behavior>`. The example above
  reads: "create_order computes total without coupon."
- **Docstring is required** and answers WHY, not what. The code below
  the docstring already shows what.
- **AAA markers are explicit**: `# Arrange`, `# Act`, `# Assert`. Short
  tests collapse to `# Arrange / Act / Assert` on one line.
- **Markers**: `@pytest.mark.unit` always; plus one domain marker
  (`auth`, `payments`, `orders`, `products`, `workflow`, `coupons`,
  `shared`). Add `@pytest.mark.slow` for tests > ~250 ms (e.g. anything
  that calls `importlib.reload`).

## Markers

Registered in [`backend/pyproject.toml`](../../backend/pyproject.toml)
under `[tool.pytest.ini_options].markers`:

| Marker      | Meaning                                                    |
| ----------- | ---------------------------------------------------------- |
| `unit`      | Default for everything under `tests/unit/`.                |
| `slow`      | > ~250 ms / shells out / reloads modules.                  |
| `auth`      | `shared.auth` (JWT claims, admin check).                   |
| `payments`  | `paypal_*` + `workflow.validate_payment` + refund flow.    |
| `orders`    | `orders.*` + feedback / notes.                             |
| `products`  | `products.*` CRUD + admin gates.                           |
| `workflow`  | Step Functions worker Lambdas.                             |
| `coupons`   | `shared.coupons` + coupon handlers.                        |
| `shared`    | Cross-cutting helpers (`response`, `validation`, `audit`). |

Run subsets:

```bash
pytest -m "unit and not slow"
pytest -m payments
pytest -m "auth or shared"
```

## Helpers (`tests/helpers.py`)

Centralized so the test suite has no local duplication:

| Helper                              | Use case                                       |
| ----------------------------------- | ---------------------------------------------- |
| `make_client_error(code, msg, op)`  | Raise typed AWS errors from mocked clients.    |
| `make_event(...)`                   | Build a synthetic API Gateway v2 event.        |
| `lambda_context()`                  | Synthetic `context` object.                    |
| `product_item(**ov)` + `seed_product` | Default Products row + put_item.             |
| `order_item(**ov)` + `seed_order`   | Default Orders row + put_item.                 |
| `customer_payload(**ov)`            | Valid `customer` request payload.              |
| `fake_http_response(...)`           | Generic `requests.Response`-shaped mock.        |
| `fake_paypal_create_response(...)`  | PayPal `POST /v2/checkout/orders` shape.       |
| `fake_paypal_capture_response(...)` | PayPal capture API shape.                       |
| `fake_paypal_get_order_response(...)` | PayPal `GET /v2/checkout/orders/{id}` shape. |
| `fake_paypal_token_response(...)`   | PayPal OAuth2 token endpoint shape.            |
| `fake_sfn_execution(...)`           | Step Functions `start_sync_execution` shape.   |
| `decode_body(response)`             | `json.loads(response["body"])` (strict).       |

**Add new helpers here when you find yourself repeating a builder in
more than one file.**

## Mocking standards

### Always use `mocker.patch`, never `unittest.mock.patch`

```python
# ✅ Yes
mock_sfn = mocker.patch("orders.create_order.sfn")
mock_sfn.start_sync_execution.return_value = fake_sfn_execution()

# ❌ No
with patch("orders.create_order.sfn") as mock_sfn:
    mock_sfn.start_sync_execution.return_value = {...}
    ...
```

`pytest-mock` auto-cleans up at test end; no `with` block. Also avoids
nested `with` pyramids when a test needs 3+ patches.

### Patch module attributes, not the boto3 root

```python
# ✅ Patch the import the handler actually uses
mocker.patch("paypal.paypal_capture.sfn")
mocker.patch("paypal.paypal_capture.requests")

# ❌ Don't patch boto3.client globally - too broad, leaks across tests
mocker.patch("boto3.client")
```

### DynamoDB → moto, not patches

```python
def test_xyz(dynamodb_tables):
    table = dynamodb_tables.Table("test-products")
    seed_product(table, stock=10)
    ...
```

The `dynamodb_tables` fixture in `conftest.py` provisions Products +
Orders with the same schema as production (`template.yaml`).

### PayPal HTTP → patch `<module>.requests`

```python
mock_requests = mocker.patch("paypal.paypal_capture.requests")
mock_requests.post.return_value = fake_paypal_capture_response("COMPLETED")
# The handler does `except requests.exceptions.RequestException`,
# so the mocked module must have an exception class assigned:
mock_requests.exceptions.RequestException = Exception
```

Use the **real** `requests.exceptions.RequestException` class if your
test needs the handler to *catch* that exception (see
`test_paypal_create_returns_502_on_paypal_network_error`).

### Cognito → never called from the backend

The backend never makes Cognito calls. To simulate an authenticated
request, use `make_event(user_id=..., groups=[...])` - it forges the
exact JWT-claims envelope that API Gateway's authorizer injects.

## Assertion philosophy

Be explicit. Vague assertions are a regression magnet.

```python
# ✅ Explicit
assert response["statusCode"] == 201
assert decode_body(response)["total"] == 500.0
assert mock_sfn.start_sync_execution.call_count == 1

# ❌ Vague
assert response  # exists?
assert response.get("body")  # truthy?
```

Always assert:

- **Exact status code.** (`200` vs `201` vs `204` matters - the SPA
  branches on it.)
- **Response payload shape**, not just presence.
- **Side effects**: DDB writes verified via `get_item`, mock call counts
  via `mock.call_count`.
- **State transitions**: when a handler changes `orderStatus`, the test
  reads it back from DDB.

## Retry / failure-path strategy

For the few places that retry (e.g. a hypothetical
`deploy_stackset_with_retry`):

- Patch `time.sleep` so the test doesn't actually wait
  (`mocker.patch("module.time.sleep")`).
- Assert `mock_sleep.call_count == expected_retries`.
- Assert the delays explicitly: `mock_sleep.assert_any_call(2.5)`.
- Cover **both** "retries then succeeds" and "exhausts all retries and
  raises".
- Cover **non-retryable** errors that must raise on the first attempt
  (e.g. `ValidationError`) - assert `call_count == 1` so a future
  refactor accidentally retrying them is caught.

## AWS mocking strategy

| AWS service       | How                                                   |
| ----------------- | ----------------------------------------------------- |
| DynamoDB          | `moto` via the `dynamodb_tables` fixture.             |
| SES               | `mocker.patch("<module>.ses")`. No actual mails sent. |
| S3                | `mocker.patch("<module>.s3")` if used; or moto.       |
| Step Functions    | `mocker.patch("<module>.sfn")`.                       |
| Cognito           | Never called - forge claims via `make_event`.         |
| ClientError       | Build with `make_client_error("Code")`.               |

For modules that read table names at **import time** (e.g.
`workflow.create_order_record`, `workflow.update_inventory`):

```python
@mock_aws
def test_xyz():
    _setup_tables()
    import workflow.create_order_record as cor
    importlib.reload(cor)  # ← refresh module-level constants
    cor.handler(payload, None)
```

Mark these with `@pytest.mark.slow` because the reload adds ~100 ms.

## What we forbid

| Anti-pattern                                  | Why                                       |
| --------------------------------------------- | ----------------------------------------- |
| `print(...)` debugging in committed tests     | Use `-s` locally; never commit prints.    |
| `time.sleep(...)` in tests                    | Always patch it. Flaky timing = flaky CI. |
| Tests that share mutable state                | Each test stands alone.                   |
| Tests depending on execution order            | Pytest randomization breaks them.         |
| Catching `Exception` to verify failure        | Use `pytest.raises(SpecificError)`.       |
| `with patch(...)` nested 3+ deep              | Use `mocker.patch` flat.                  |
| Reaching into private `_helpers` of handlers  | Test the public boundary.                 |
| Asserting log output                          | Brittle. Test the side-effect instead.    |
| Live AWS / live PayPal in unit tests          | Slow, flaky, leaks. Move to integration.  |

## Adding a new test file

1. Pick the domain folder (`backend/tests/unit/<domain>/`).
2. Name the file `test_<module_under_test>.py`.
3. Top of file: module docstring explaining what's under test.
4. Each test: one marker pair, AAA structure, docstring with the WHY.
5. Reuse helpers from `tests/helpers.py`. If you'd be the second person
   writing the same builder, lift it into `helpers.py`.

## Running locally

```bash
cd backend

# Full suite
poetry run pytest tests/unit -v

# Fast subset (skip slow reloads)
poetry run pytest tests/unit -m "unit and not slow" -v

# One domain
poetry run pytest tests/unit -m payments

# With coverage
poetry run pytest tests/unit --cov=src --cov=layers/shared/python
```

CI runs the full suite on every prod merge (gates the deploy). Dev
PRs skip tests by design (fast feedback).
