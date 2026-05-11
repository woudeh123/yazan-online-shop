# Missing Tests

Backed by `backend/tests/`:

- `unit/test_orders.py`, `unit/test_products.py`, `unit/test_shared.py`.
- `integration/__init__.py` only — no integration tests.
- Frontend: zero specs in `frontend/src/`.

## Coverage gap analysis

For the **full** matrix see [features/FEATURE_MATRIX.md](../features/FEATURE_MATRIX.md). This file is the prioritised TODO.

## Recommended order to add tests (highest leverage first)

### 1. `update_inventory` conditional decrement (HIGH)

- Race between two orders for the same SKU.
- Verify the loser gets `orderStatus = needs_refund_out_of_stock` + `inventoryError`.
- Use `moto` for DynamoDB; simulate concurrent `start_execution`s by hand-invoking the worker twice.

### 2. PayPal capture (HIGH)

- Mock `requests.post` for `/capture`:
  - `200 + status:COMPLETED` → DDB updated, workflow started.
  - `200 + status:DECLINED` → DDB updated to pending; no workflow.
  - `502 / timeout` → 502 response; DDB unchanged.
- Verify the "already captured" early-return.

### 3. Webhook (HIGH)

- Replay sandbox payloads for the three handled event types.
- Verify the `scan FilterExpression` is parametrized (no string interpolation).
- Verify a forged event with wrong signature is rejected in live mode.

### 4. Coupon math (`shared.coupons`)

- Already partly covered in `test_shared.py`. Fill in:
  - percent value > 100 — should cap at subtotal.
  - fixed value > subtotal — should cap.
  - `expiresAt` malformed → not expired.
  - `usedCount >= maxUses` → invalid with the right German reason.

### 5. `create_order` happy path + every 4xx

- Customer fields missing / malformed.
- Item id missing / >64 chars.
- Quantity 0 / negative / >100.
- Stock insufficient.
- Bad coupon.
- Workflow start failure.

### 6. `paypal_create` similar matrix

- Same input matrix as `create_order` plus PayPal API failure.
- Mock the `requests.post`-on-PayPal call.

### 7. Step Functions integration

- Use `step-functions-local` or `aws-stepfunctions-mock`.
- Drive a happy execution end-to-end.
- Drive a failing `ValidatePayment` → assert `PaymentFailed` terminal.
- Drive a failing `UpdateInventory` → assert `CompensateOrder` + order flag.

### 8. Frontend service unit tests (Karma / Jasmine)

- `AuthService.signIn` with mocked Cognito returning various failures.
- `CartService` localStorage round-trip.
- `OrderService.createOrder` HTTP shape.
- `CouponService.validate` error mapping.

### 9. End-to-end (Cypress / Playwright)

- Golden path: list → detail → add to cart → checkout → PayPal sandbox approve → order on `/orders`.
- Admin path: log in → change order status → verify customer mail receipt.

## Test infrastructure recommendations

- Use `moto` (already in dev deps) for AWS mocks — boto-compatible, no live AWS.
- Use `pytest-mock` for `requests` patching to keep `shared.paypal` untouched.
- Add `pytest-cov` and gate prod deploys on coverage on `shared/*` ≥ 80%.
- Frontend: add Karma specs incrementally; or migrate to Vitest if Angular 17 standalone migration ever happens.

## Anti-patterns to avoid in new tests

- **Do not** test private helpers in isolation if they're trivial — test the handler.
- **Do not** mock DynamoDB calls inline; use `moto` for realism.
- **Do not** test that `print(...)` was called.
- **Do** assert HTTP status codes AND response body shape.
- **Do** assert DynamoDB side effects via `get_item`/`scan` after the handler runs.
