# Orders API

All endpoints require a valid Cognito JWT unless marked Public.

## `POST /orders` — Create order

- **Lambda**: `lambdas/orders/create_order.py`
- **Auth**: user
- **Body**:
  ```json
  {
    "items": [{"id": "<productId>", "quantity": 1}],
    "customer": {"name": "...", "email": "...", "street": "...", "zip": "...", "city": "..."},
    "paymentMethod": "paypal" | "bank_transfer",
    "paypalOrderId": "STR | null",
    "couponCode": "STR | null"
  }
  ```
- **Request flow**:
  1. JWT validated by gateway → `get_user_id`.
  2. `shared.validation` checks customer fields.
  3. For each item: `Products.get_item` + stock check (`stock >= quantity`).
  4. Server recomputes `subtotal`, `discount` (via `shared.coupons.discount_for`), `total`. Client values ignored.
  5. `sfn.start_sync_execution(OrderWorkflow, ...)` — synchronous so the customer sees workflow errors immediately.
  6. `shared.coupons.increment_usage(code)` best-effort after success.
- **DynamoDB**: reads `Products + Coupons`, writes via the workflow (`Orders`).
- **Side effects**: starts Step Functions execution, increments coupon counter, sends customer + seller confirmation emails (inside workflow).
- **Errors**:
  - `400` validation failures (missing fields, malformed types, bad coupon).
  - `404` product not found.
  - `409` insufficient stock (with German message).
  - `500` workflow start failure.

## `GET /orders` — List orders

- **Lambda**: `lambdas/orders/list_orders.py`
- **Auth**: user (admin gets all orders, non-admin gets only their own).
- **Request flow**:
  - If `is_admin` → `scan` (no per-user filter).
  - Else → `query KeyConditionExpression: userId = :uid`.
  - Sorted by `createdAt` descending in memory.
- **DynamoDB**: `Orders` (scan or query).
- **Notable**: admin scan is the entire table; replace with a paginated query past ~10k orders.

## `POST /orders/{orderId}/feedback` — Submit feedback

- **Lambda**: `lambdas/orders/create_feedback.py`
- **Auth**: user (must own the order).
- **Body**: `{"rating": 1-5, "comment": "STR"}`.
- **DynamoDB**: reads `Orders` to verify ownership, writes `OrderFeedback`.
- **Side effect**: SES email to admin (via `shared.mail.feedback_admin_email_html`).

## `GET /orders/{orderId}/feedback` — Read my feedback

- **Lambda**: `lambdas/orders/get_feedback.py`
- **Auth**: user (only the row keyed by their `userId`).

## `PATCH /orders/{orderId}/note` — Customer note

- **Lambda**: `lambdas/orders/update_order_note.py`
- **Auth**: user (must own the order).
- **Body**: `{"note": "STR"}` (≤ 500 chars).
- **Side effect**: SES email to admin (`shared.mail.note_admin_email_html`).
