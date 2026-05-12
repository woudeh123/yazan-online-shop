# Unit Test Plan

**Scope:** Unit tests only. No integration, no E2E, no Step Function end-to-end runs, no API contract tests. Each test exercises one function or one method on one class, with all I/O mocked.

**Priority order:** Tier 1 first (payments + orders + auth). Tier 2 after Tier 1 is green. Anything not on this list is explicitly out of scope for the first pass.

---

## Tier 1 — must-have

These run on every change. They cover money, identity, and stock — the three places where a bug becomes a customer refund.

### Backend (Python)

| Module | File | What we test | Mock |
|---|---|---|---|
| Coupons (pure logic) | [backend/layers/shared/python/shared/coupons.py](../backend/layers/shared/python/shared/coupons.py) | `normalize_code`, `coupon_is_active`, `discount_for` | none — pure |
| Validation | [backend/layers/shared/python/shared/validation.py](../backend/layers/shared/python/shared/validation.py) | every `require_*` / `optional_*` happy + bad path | none — pure |
| Auth claims | [backend/layers/shared/python/shared/auth.py](../backend/layers/shared/python/shared/auth.py) | `get_user_id/email/groups`, `is_admin` against all known claim shapes | none — pure |
| Response helpers | [backend/layers/shared/python/shared/response.py](../backend/layers/shared/python/shared/response.py) | `success`, `error`, `parse_body` | none — pure |
| Create order | [backend/src/lambdas/orders/create_order.py](../backend/src/lambdas/orders/create_order.py) | unauthorized, bad input, stock check, totals, coupon application | DynamoDB (moto), `sfn` client |
| PayPal capture | [backend/src/lambdas/paypal/paypal_capture.py](../backend/src/lambdas/paypal/paypal_capture.py) | order-belongs-to-user check, paypalOrderId mismatch, already-captured, status mapping | DynamoDB (moto), `requests`, `sfn` |
| PayPal create | [backend/src/lambdas/paypal/paypal_create.py](../backend/src/lambdas/paypal/paypal_create.py) | total computation, request payload shape | `requests`, env |
| Validate payment (workflow) | [backend/src/lambdas/workflow/validate_payment.py](../backend/src/lambdas/workflow/validate_payment.py) | mock-order short circuit, status COMPLETED/APPROVED accept, other rejects, capture id extraction | `requests` |
| Update inventory (workflow) | [backend/src/lambdas/workflow/update_inventory.py](../backend/src/lambdas/workflow/update_inventory.py) | decrement happy path, ConditionalCheckFailed → order flagged for refund | DynamoDB (moto) |
| Create order record (workflow) | [backend/src/lambdas/workflow/create_order_record.py](../backend/src/lambdas/workflow/create_order_record.py) | float→Decimal coercion, optional PayPal fields are only set when present | DynamoDB (moto) |

### Frontend (Angular / Jasmine)

| Service | File | What we test | Mock |
|---|---|---|---|
| Cart | [frontend/src/app/core/services/cart.service.ts](../frontend/src/app/core/services/cart.service.ts) | add (new + dup), remove, setQuantity (incl. <1 → remove), clear, has, count$ emissions, malformed JSON in storage | localStorage (real, cleared per test) |
| Auth (pure parts only) | [frontend/src/app/core/services/auth.service.ts](../frontend/src/app/core/services/auth.service.ts) | `isAdmin`, `idToken`/`accessToken` getters, `rememberMe` flag, idle-watch start/stop side-effects on logout | Cognito SDK stubbed; no real network |
| Coupon | [frontend/src/app/core/services/coupon.service.ts](../frontend/src/app/core/services/coupon.service.ts) | every method dispatches the right URL + body | `HttpTestingController` |
| Order | [frontend/src/app/core/services/order.service.ts](../frontend/src/app/core/services/order.service.ts) | every method dispatches the right URL + body | `HttpTestingController` |

---

## Tier 2 — after Tier 1 is green

| Module | File | What we test |
|---|---|---|
| Coupon validate endpoint | [backend/src/lambdas/coupons/validate_coupon.py](../backend/src/lambdas/coupons/validate_coupon.py) | unauthorized, missing code, bad subtotal, invalid coupon, success payload shape |
| Admin coupons CRUD | [backend/src/lambdas/coupons/admin_coupons.py](../backend/src/lambdas/coupons/admin_coupons.py) | non-admin rejected, create/list/delete validation |
| Refund order | [backend/src/lambdas/admin/refund_order.py](../backend/src/lambdas/admin/refund_order.py) | admin-only, status transitions |
| Update order status | [backend/src/lambdas/admin/update_order_status.py](../backend/src/lambdas/admin/update_order_status.py) | enum check, tracking/carrier validation |
| Product CRUD | [backend/src/lambdas/products/](../backend/src/lambdas/products/) | admin-only mutation, input validation |
| Submit review | [backend/src/lambdas/reviews/submit_review.py](../backend/src/lambdas/reviews/submit_review.py) | rating range, one-review-per-order-per-user |
| Wishlist | [backend/src/lambdas/wishlist/](../backend/src/lambdas/wishlist/) | per-user scoping |
| Newsletter | [backend/src/lambdas/newsletter/](../backend/src/lambdas/newsletter/) | subscribe/unsubscribe with email validation |
| Send confirmation (workflow) | [backend/src/lambdas/workflow/send_confirmation.py](../backend/src/lambdas/workflow/send_confirmation.py) | SES `send_email` is called with correct subject/recipient |
| Frontend product/wishlist/review services | [frontend/src/app/core/services/](../frontend/src/app/core/services/) | URL + body for each method via `HttpTestingController` |
| Frontend guards | [auth.guard.ts](../frontend/src/app/auth.guard.ts), [admin.guard.ts](../frontend/src/app/admin.guard.ts) | redirect / allow based on `AuthService` state |

---

## Out of scope (not now)

- API Gateway → Lambda integration tests
- Real PayPal sandbox calls
- Real Cognito sign-up flow
- Real Step Functions execution
- Angular component template rendering / E2E
- Visual regression
- Performance / load
- CI orchestration

No "referrals" code exists in the repo — the original brief listed it, but there is nothing to test there. Item dropped.

---

## What is mocked, and how

| Dependency | Mock approach |
|---|---|
| DynamoDB | `moto` `@mock_aws` — tables created in `dynamodb_tables` fixture in [backend/tests/conftest.py](../backend/tests/conftest.py) |
| Boto3 clients (`sfn`, `ses`, `s3`) | `unittest.mock.patch` on the module-level client (e.g. `patch("orders.create_order.sfn")`) |
| PayPal HTTP | `unittest.mock.patch("<module>.requests")` — return a fake `resp` with `.json()` / `.status_code` / `.raise_for_status()` |
| Cognito (backend) | nothing to mock — backend only reads JWT claims out of the event; use `make_event(user_id=..., groups=[...])` |
| Cognito (frontend) | the `amazon-cognito-identity-js` classes are replaced via Jasmine spies on prototype methods, OR the service is sliced so pure logic is tested without instantiating the SDK |
| Step Functions | `patch("<module>.sfn")` — assert `.start_execution(...)` / `.start_sync_execution(...)` was called with the right input; never run real state machine |
| Frontend HTTP | `HttpTestingController` from `@angular/common/http/testing` |
| Frontend localStorage | real — cleared in `beforeEach`/`afterEach` |

---

## What we do NOT test at the unit level

- That a Lambda is wired to a route in `template.yaml`
- That a Step Function transitions Task→Task correctly
- That CORS / API Gateway headers are set
- That IAM permissions are sufficient
- That a request flowing from Angular hits the right Lambda
- "It works end to end"

Those are real concerns — they belong in manual smoke tests for now, and possibly in a future integration-test layer. Not here.

---

## Definition of done for this pass

- Every Tier 1 module above has at least one unit test for the happy path AND at least one for the most common failure mode.
- `pytest backend/tests/unit/ -q` passes and finishes in under 10 seconds.
- `ng test --watch=false` passes for the listed services.
- No test reaches the network. No test reads from real DynamoDB. No test calls real PayPal.
