# Feature Test Matrix

Existing automated tests (`backend/tests/`):

- `tests/unit/test_orders.py`
- `tests/unit/test_products.py`
- `tests/unit/test_shared.py`
- `tests/integration/` — `__init__.py` only (no tests yet)

Frontend test files: none committed in `frontend/src/` (Karma config exists per Angular default but no specs in the repo).

## Coverage matrix

| System                          | Criticality | Existing tests                            | Estimated coverage | Risk |
| ------------------------------- | ----------- | ----------------------------------------- | ------------------ | ---- |
| Cognito auth (frontend)         | T1          | none                                      | 0%                 | HIGH (UX-critical, but SDK is widely battle-tested) |
| API JWT authorizer              | T1          | n/a (managed by AWS)                      | n/a                | LOW |
| Product list / detail (read)    | T2          | `test_products.py` (unit, moto)           | ~60% (happy path)  | LOW |
| Product CRUD (admin)            | T2          | `test_products.py`                        | ~40%               | MEDIUM |
| Cart (frontend only)            | T1          | none                                      | 0%                 | MEDIUM |
| Checkout — PayPal create        | T1          | partial coverage indirectly via test_orders | ~20%             | **HIGH** |
| Checkout — PayPal capture       | T1          | none                                      | 0%                 | **HIGH** |
| Checkout — bank transfer        | T1          | `test_orders.py` (some)                   | ~30%               | **HIGH** |
| Step Functions workers          | T1          | none (no unit coverage on `workflow/*`)   | 0%                 | **HIGH** |
| OrderWorkflow end-to-end        | T1          | none                                      | 0%                 | **HIGH** |
| PayPal webhook                  | T1          | none                                      | 0%                 | **HIGH** |
| Coupon validation               | T2          | none directly (covered via order tests)   | ~20%               | MEDIUM |
| Inventory decrement (conditional) | T1        | none                                      | 0%                 | **HIGH** |
| Admin status change + invoice   | T2          | none                                      | 0%                 | MEDIUM |
| Refund                          | T2          | none                                      | 0%                 | MEDIUM |
| Newsletter signup + coupon mint | T3          | none                                      | 0%                 | LOW |
| Wishlist                        | T3          | none                                      | 0%                 | LOW |
| Reviews                         | T3          | none                                      | 0%                 | LOW |
| Sales dashboard aggregation     | T2          | none                                      | 0%                 | MEDIUM |
| GDPR export                     | T2          | none                                      | 0%                 | MEDIUM |
| `shared.coupons` math           | T1          | `test_shared.py` (some)                   | ~50%               | MEDIUM |
| `shared.validation`             | T1          | `test_shared.py`                          | ~70%               | LOW |
| `shared.auth` claim parsing     | T1          | `test_shared.py`                          | ~50%               | LOW |

## Highest-leverage tests to add

(Order matters — top items have the biggest blast-radius reduction.)

1. **Inventory decrement** — unit test that simulates a race where two orders both pass the `paypal_create` stock check but only one wins the `update_inventory` conditional write. Verify the loser is flagged `needs_refund_out_of_stock`.
2. **PayPal capture happy + sad** — mock PayPal API responses for `COMPLETED`, `DENIED`, network timeout; assert DynamoDB state + workflow start.
3. **OrderWorkflow integration** — drive the state machine with mocked Lambda invokers via moto / step-functions-local, verify state transitions and `Catch` routes.
4. **Coupon math** — exhaustive `discount_for` table (percent caps, fixed > subtotal, negative, malformed `expiresAt`).
5. **Webhook** — replay sandbox payloads through the handler, verify idempotent updates and correct event-type → status mapping.
6. **Frontend checkout** — Cypress / Playwright golden path: add to cart → checkout → PayPal sandbox approve → "danke" page.

## Fragile areas without automated coverage

- **`paypal_create.handler`** — the longest and most coupled Lambda (validation + DynamoDB + PayPal + DDB update). High-value rewrite candidate with a real test harness.
- **`update_order_status.handler`** — admin transitions; mail attachment building; statusHistory append.
- **`recent_sales.handler`** — public, unauth'd, scans the whole Orders table — DoS-ish if traffic spikes.
- **`sales_dashboard.handler`** — biggest Lambda, lots of arithmetic; quietly drifts as new features get added.

## Suggested test commands

```bash
# Backend (existing)
cd backend && poetry run pytest tests/ -v

# Backend (with coverage when added)
cd backend && poetry run pytest --cov=src --cov=layers/shared/python/shared

# Frontend (none yet)
cd frontend && ng test  # placeholder — no specs in repo
```
