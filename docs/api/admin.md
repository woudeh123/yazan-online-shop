# Admin API

Every admin endpoint enforces `is_admin(event)` and writes an audit row via `shared.audit.log(...)` on mutation. Authorizer-gated by the Cognito JWT, then role-gated in the handler.

## Orders

### `PATCH /admin/orders/{orderId}/status`

- **Lambda**: `lambdas/admin/update_order_status.py`
- **Body**: `{"status", "trackingNumber", "carrier", "note"}`.
- **Allowed statuses**: `pending`, `paid`, `shipped`, `delivered`, `returned`, `cancelled`.
- **Flow**:
  1. Query Orders GSI `orderId-index`.
  2. `SET orderStatus + statusHistory (list_append)`.
  3. Audit log.
  4. If `status in {shipped, delivered, returned}` — send SES mail. `shipped` attaches the PDF invoice (falls back to plain HTML on PDF failure).
- **Memory**: 512 MB; **timeout**: 30 s (PDF generation needs headroom).

### `POST /admin/orders/{orderId}/refund`

- **Lambda**: `lambdas/admin/refund_order.py`
- **Body**: `{"note": "STR", "amount": float | null}`.
- **Flow**:
  1. Query order via GSI.
  2. Reject if already refunded.
  3. If `paymentMethod == "paypal"` → POST `/v2/payments/captures/{captureId}/refund` (partial-amount supported).
  4. Update order (`orderStatus`, `paymentStatus`, `refundedAmount`, `refundedAt`, `statusHistory`).
  5. SES customer mail.
  6. Audit log.
- **Errors**:
  - `400` already refunded / no `paypalCaptureId` / amount out of range.
  - `502` PayPal refund failed — order **not** updated.

### `GET /admin/orders/export`

- **Lambda**: `lambdas/admin/export_orders_csv.py`
- **Returns**: CSV of orders. Audited.

### `GET /admin/orders/{orderId}/feedback`

- **Lambda**: `lambdas/admin/list_feedback.py`
- Lists every feedback row for an order (PK on `OrderFeedback` is `orderId`).

## Coupons

### `GET /admin/coupons` / `POST /admin/coupons` / `DELETE /admin/coupons/{code}`

- **Lambda**: `lambdas/coupons/admin_coupons.py` (multi-route).
- **Notable**:
  - `POST` uses `ConditionExpression: attribute_not_exists(code)` — overwrite is rejected with 409.
  - Codes are normalised (`UPPER`, trim, ≤32 chars).
  - Audit log on create + delete.

## Ad spend + monthly goals

- **Lambda**: `lambdas/admin/admin_insights.py` (multi-route).
- Routes:
  - `GET /admin/ad-spend` — scan + sort.
  - `POST /admin/ad-spend` — upsert (`date` YYYY-MM-DD, `channel` regex, `amount` 0–100k).
  - `DELETE /admin/ad-spend/{date}/{channel}`.
  - `GET /admin/goal/{month}` (YYYY-MM).
  - `PUT /admin/goal/{month}` — `profitGoal` 0–100k.

## Dashboard

### `GET /admin/sales-dashboard`

- **Lambda**: `lambdas/admin/sales_dashboard.py`
- **Timeout**: 30 s.
- **Flow**: scans `Orders + Products + AdSpend + Goals`, computes the metrics listed in the handler docstring (revenue by bucket, net profit, ROAS, return rate, dead stock, low stock, top products, goal progress, sparkline).
- **Notable**: scan-based. Replace with a precomputed nightly summary table once Orders > ~100k.

### `GET|POST|PATCH|DELETE /admin/todos[/...]`

- **Lambda**: `lambdas/admin/todos.py` (single dispatcher).
- **Storage**: `TodosTable` — composite PK `(userId, itemId)` so each admin has a private list. PITR enabled; included in the prod backup plan.
- **Routes**:
  - `GET    /admin/todos` — list the caller's items (newest first).
  - `POST   /admin/todos` — create a new item (title required; type ∈ task / reminder / goal / note).
  - `PATCH  /admin/todos/{itemId}` — partial update (status, fields, images).
  - `DELETE /admin/todos/{itemId}` — remove the row (S3 images intentionally not deleted).
  - `POST   /admin/todos/upload-url` — pre-signed S3 POST for attaching an image, key prefix `todos/<userId>/<uuid>/...` so it never lands in the public product gallery.
- **Frontend**: [`features/admin-todos/admin-todos.component.ts`](../../frontend/src/app/features/admin-todos/admin-todos.component.ts) at route `/admin/todos`.

### `GET /admin/inventory-dashboard`

- **Lambda**: `lambdas/admin/inventory_dashboard.py`
- **Timeout**: 30 s.
- **Flow**: scans `Orders + Products`, joins them into a full per-product analytics table (stock, sold30d/90d/all, revenue30d, profit30d, velocity, days-of-stock-left, daysIdle, status). Also returns `restockRecommendations` (sized via velocity × 30-day target) and `saleCandidates` (15/30/50 % discount tiers based on idle days).
- **Query**: `?format=csv` streams the per-product table as CSV (UI uses the authed `HttpClient` so the JWT is sent — a plain anchor `download` would 401).
- **Frontend**: rendered by [`features/admin-inventory/admin-inventory.component.ts`](../../frontend/src/app/features/admin-inventory/admin-inventory.component.ts) at route `/admin/inventory`.
- **Notable**: scan-based, same trade-off as the sales dashboard.

## Reviews

### `GET /admin/reviews`

- **Lambda**: `lambdas/reviews/admin_list_reviews.py`

### `DELETE /admin/reviews/{userId}`

- **Lambda**: `lambdas/reviews/delete_review.py`
- Audited.

## Audit log

### `GET /admin/audit`

- **Lambda**: `lambdas/admin/list_audit.py`
- Scan + sort the AuditLog table.

## Seed

### `POST /admin/seed-products`

- **Lambda**: `lambdas/admin/seed_products.py`
- Bootstraps the catalog with a hard-coded set of laptops. For dev / fresh stacks.

## Cross-cutting

- Every admin mutation calls `shared.audit.log(actor, action, target, details)`. Audit failure must not block the business action (`try/except + print`).
- Every admin mutation can produce a customer-facing side-effect (mail, refund, stock change) — keep the [operations/incident-response.md](../operations/incident-response.md) playbook handy.
