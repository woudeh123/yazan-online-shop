# Payments API

Three endpoints — all PayPal. No direct card processing.

## `POST /paypal/create-order` — Create PayPal order

- **Lambda**: `lambdas/paypal/paypal_create.py`
- **Auth**: user
- **Body** (`PaypalService.createOrder` request):
  ```json
  {
    "items": [{"id": "...", "quantity": 1}],
    "customer": {"name": "...", "email": "...", "street": "...", "zip": "...", "city": "..."},
    "couponCode": "STR | null"
  }
  ```
- **Request flow**:
  1. Validate customer + items (`shared.validation`).
  2. Stock check per item (`Products.get_item`).
  3. Server-side coupon revalidation (`shared.coupons`).
  4. **Write pending order to DynamoDB** (status `pending`, `paymentStatus: pending`).
  5. Get PayPal access token (OAuth2 client_credentials).
  6. POST `/v2/checkout/orders` with breakdown (`item_total + shipping − discount = amount`).
  7. Save `paypalOrderId` back onto the order row.
- **DynamoDB**: `Products` (read), `Coupons` (read), `Orders` (write + update).
- **External**: `https://api-m.{sandbox,m}.paypal.com/v2/checkout/orders` (15 s timeout).
- **Failure modes**:
  - PayPal 4xx/5xx → 502; the local order is updated to `paymentStatus: failed`.
  - Coupon expired / used up → 400 with a localised reason (`shared.coupons.coupon_is_active`).
  - Out of stock → 409.

## `POST /paypal/capture-order` — Capture payment

- **Lambda**: `lambdas/paypal/paypal_capture.py`
- **Auth**: user (must own the order)
- **Body**: `{"orderId": "...", "paypalOrderId": "..."}`.
- **Request flow**:
  1. Look up order by `(userId, orderId)`.
  2. Verify `paypalOrderId` matches what we saved.
  3. Reject if already captured (`paymentStatus == "completed"`).
  4. POST `/v2/checkout/orders/{paypalOrderId}/capture`.
  5. If `COMPLETED` → update order to `paid/completed`, capture `paypalCaptureId`.
  6. Start `OrderWorkflow` execution (best-effort — failure logged, not surfaced).
- **DynamoDB**: `Orders` (read + update).
- **External**: PayPal capture API.
- **Side effects**: workflow execution → inventory decrement + confirmation email.

## `POST /paypal/webhook` — Async event handler

- **Lambda**: `lambdas/paypal/paypal_webhook.py`
- **Auth**: **public** (PayPal calls it; verification is done in code).
- **Verification**: `POST /v1/notifications/verify-webhook-signature` against PayPal. Needs `PAYPAL_WEBHOOK_ID` env var (currently not wired in `template.yaml` parameters — verification is permissive in sandbox, strict in live).
- **Handled events**:
  - `PAYMENT.CAPTURE.COMPLETED` → `paid / completed`.
  - `PAYMENT.CAPTURE.DENIED` → `payment_failed / failed`.
  - `PAYMENT.CAPTURE.REFUNDED` → `returned / refunded`.
- **DynamoDB**: `scan FilterExpression: paypalOrderId = :ppid, Limit=100` to find the order, then `update_item`.
- **Idempotency**: updates are simple SETs; replays are safe.
- **Returns 200 even when the order isn't found** so PayPal stops retrying.

## Notes on PayPal client/secret

Stored as CloudFormation `NoEcho` parameters and injected as Lambda env vars on `paypal_*` and `validate_payment` only. Refund Lambda also receives them.

`PAYPAL_MODE` is set per-stack (`sandbox` for dev, `live` for prod). Don't mix client IDs across modes — PayPal will reject.
