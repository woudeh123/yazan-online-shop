# Top Risks (Prioritized)

Concrete, file-referenced risks. Priority is **HIGH** (loses money / data integrity), **MEDIUM** (degrades reliability), **LOW** (annoyances).

---

## HIGH

### 1. No real compensation on workflow failures

- **Where**: `backend/template.yaml` — `CompensatePayment`, `CompensateOrder` are Fail states.
- **Symptom**: PayPal capture succeeded but `CreateOrderRecord` / `UpdateInventory` failed → money taken, order not created or stock not reserved. The admin must find the failed execution in CloudWatch and refund manually.
- **Mitigation today**: `update_inventory.handler._flag_order_for_refund` sets `orderStatus = needs_refund_out_of_stock` so the admin order list surfaces it. Workflow itself does not refund.
- **Fix**: add an `AutoRefund` task before each Fail state; reuse the logic in `refund_order.py`.

### 2. PayPal webhook verification half-wired

- **Where**: `backend/src/lambdas/paypal/paypal_webhook.py` — reads `PAYPAL_WEBHOOK_ID` from env.
- **Symptom**: `template.yaml` doesn't pass `PAYPAL_WEBHOOK_ID` to the webhook Lambda, so verification is skipped (with a `WARNING:` log). Sandbox: permissive. Live: blocks 403 only if `PAYPAL_MODE == live`. A forged webhook could update order status if the ID isn't set.
- **Fix**: thread `PayPalWebhookId` parameter through SAM and require it in prod.

### 3. Inventory decrement → product deletion

- **Where**: `lambdas/workflow/update_inventory.py` — when stock hits 0 we **delete** the product row.
- **Symptom**: a popular SKU at stock=1 ordered by two customers nearly-simultaneously: first one wins the conditional decrement, deletes the product, second one's `paypal_create.handler` had already cached the product into `order_items[]` but the product no longer exists when re-read later (e.g. by `list_orders`).
- **Risk**: order rows reference now-deleted product IDs; admin UI shows orphans.
- **Fix**: soft-delete with `archived=true` instead of `delete_item`. Keeps the row for joins, hides from `list_products`.

### 4. No test coverage on Tier 1 paths

- See [features/FEATURE_MATRIX.md](../features/FEATURE_MATRIX.md). Capture, webhook, workflow workers, inventory race — all 0%.
- **Risk**: regressions ship undetected. Manual smoke test post-deploy is the only line of defense.

### 5. Orders scanned by `paypalOrderId` (webhook)

- **Where**: `paypal_webhook.handler` does `Orders.scan(FilterExpression: paypalOrderId = :ppid, Limit=100)`.
- **Symptom**: at >10k orders, webhook latency creeps; at >100k, webhook starts dropping events because PayPal will time out before the scan finishes.
- **Fix**: add a `paypalOrderId-index` GSI on `Orders`.

---

## MEDIUM

### 6. `recent_sales` scans the whole Orders table — and is public

- **Where**: `lambdas/public/recent_sales.py`, route `/recent-sales` with `Authorizer: NONE`.
- **Symptom**: scan-based and unauthenticated. Cost + latency grow with order count; throttle at 25 rps softens DoS but doesn't fix the scan.
- **Fix**: precompute a cached "recent paid orders" payload on order-paid (write to a small DDB row or S3) and serve that.

### 7. `paypal_create` lambda is the longest, most coupled handler

- **Where**: `lambdas/paypal/paypal_create.py` — 260+ lines, validation + DDB reads + DDB writes + PayPal call + DDB update + error mapping.
- **Symptom**: hard to test, hard to extend. Currency, shipping, and tax additions will multiply complexity.
- **Fix**: extract `_build_order_lines(items)`, `_apply_coupon(subtotal, code)`, `_create_paypal_order(...)` into separate functions and unit-test each.

### 8. `OrderWorkflow` definition duplicates the workflow input contract

- **Where**: `create_order.py:workflow_input` + `paypal_capture.py:workflow_input`.
- **Symptom**: two places to keep in sync. Any new field has to be added in both.
- **Fix**: move the dict builder to `shared/orders.py` and import from both Lambdas.

### 9. No "right to be forgotten" endpoint (GDPR Art. 17)

- **Where**: not implemented. Admin must delete Cognito user + manually clean up 4 tables.
- **Fix**: a `DELETE /account` Lambda that purges in the right order (orders last, since other tables reference orderId). Audit-log the deletion.

### 10. `SendConfirmation` failures are invisible

- **Where**: `lambdas/workflow/send_confirmation.py` — exceptions caught with `print(...)`; Step Function's `Catch` falls through to `OrderCompleted`.
- **Symptom**: a degraded SES sends `OrderCompleted` even though no mail went out. No alarm.
- **Fix**: emit a CloudWatch metric `EmailSendFailures` and alarm on it. Until then, periodic CloudWatch Logs Insights search for `Customer email failed`.

### 11. Coupon `usedCount` is non-atomic

- **Where**: `shared/coupons.increment_usage` — plain `ADD usedCount :one`.
- **Symptom**: at scale + same code used by multiple orders within milliseconds, `usedCount` can lag the actual usage. Acceptable today (admin can reset).
- **Fix when**: high-frequency promo campaigns; switch to conditional update with `maxUses` enforcement at write time.

### 12. Admin UI is monolithic

- **Where**: `frontend/src/app/features/admin/admin.component.{ts,html,scss}`.
- **Symptom**: hard to test, hard to extend, hard to onboard. Probably >1000 lines today.
- **Fix**: split into `admin-orders`, `admin-products`, `admin-coupons`, `admin-reviews`, `admin-insights` child components under a single shell route.

### 13. `list_orders` for admin scans the whole table and sorts in memory

- **Where**: `lambdas/orders/list_orders.py:30`.
- **Symptom**: O(orders) memory + O(n log n) sort per admin page load.
- **Fix**: add a `status-createdAt-index` GSI + pagination.

---

## LOW

### 14. `update_inventory` deletes the row on stock=0

- See HIGH #3. Even when there's no race, deletion makes legitimate analytics (deal-sold-out) impossible without a separate event log.
- **Data-loss mitigation**: PITR is on for all tables — a wrong delete can be restored within 35 days via [docs/operations/backup-recovery.md](../operations/backup-recovery.md). Does **not** fix the analytics gap.

### 15. PayPal access-token requests aren't cached

- **Where**: every PayPal-touching Lambda re-exchanges `client_credentials` per invocation.
- **Symptom**: ~50–100 ms cold latency per Lambda call. Negligible per invocation but adds up.
- **Fix**: module-level token cache with TTL (≤ token validity ~32200 s).

### 16. No CloudFront access logs

- **Where**: `CloudFrontDistribution` config — no `Logging` block.
- **Symptom**: can't trace caching issues or geo distribution.

### 17. Frontend has zero specs

- **Where**: `frontend/src/` — no `.spec.ts` files.
- **Symptom**: any refactor of services / components is naked.

### 18. The `cart` state directory exists but is empty

- **Where**: `frontend/src/app/state/cart/` is an empty folder. The actual cart state lives in `CartService`.
- **Symptom**: misleading directory; future engineers expect NgRx feature module.
- **Fix**: either populate or delete.

### 19. No CORS preflight allow-list for `Authorization` header on every route

- Currently the CORS config explicitly includes `Authorization` in `AllowHeaders`. Fine.
- **Risk if changed**: the API would silently start blocking auth preflights.

### 20. No automated email-template QA

- HTML mails are concatenated strings inside `shared/mail.py`. A typo in `<table>` etc. ships unnoticed.
