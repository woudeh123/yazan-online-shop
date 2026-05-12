# End-to-End Flows

For each flow: trigger → steps → services → DynamoDB writes → external calls → emails → failure points.

---

## 1. PayPal checkout (registered user)

**Trigger**: user on `/checkout` clicks PayPal button after entering address.

```mermaid
sequenceDiagram
  participant FE as Angular
  participant API as API GW (JWT)
  participant PC as paypal_create
  participant P as PayPal
  participant O as Orders DB
  participant Pr as Products DB
  participant C as Coupons DB
  participant CAP as paypal_capture
  participant SF as Step Functions
  participant W as Workers
  participant SES

  FE->>API: POST /paypal/create-order
  API->>PC: invoke (claims.sub)
  PC->>Pr: get_item × N (stock check)
  PC->>C: get_item (coupon)
  PC->>O: put_item (pending order)
  PC->>P: POST /v2/checkout/orders
  P-->>PC: paypalOrderId
  PC->>O: update_item (paypalOrderId)
  PC-->>FE: {orderId, paypalOrderId}
  FE->>P: user approves in PayPal UI
  FE->>API: POST /paypal/capture-order
  API->>CAP: invoke
  CAP->>P: POST /capture
  P-->>CAP: COMPLETED
  CAP->>O: update_item (paid/completed)
  CAP->>SF: start_execution(OrderWorkflow)
  SF->>W: ValidatePayment → CreateOrderRecord → UpdateInventory → SendConfirmation
  W->>Pr: stock - qty (ConditionExpression)
  W->>SES: send customer + seller emails
  SF-->>CAP: (async, no return)
  CAP-->>FE: {paymentStatus: completed}
```

**Failure points**:
- PayPal API timeout → order remains `pending`, customer prompted to retry.
- Stock check fails in `paypal_create` → 409 with German error message, no order saved.
- Stock check fails in `UpdateInventory` (post-payment) → order flagged `needs_refund_out_of_stock`, admin notified to refund.
- SES failure on confirmation → workflow still succeeds (`SendConfirmation` is a `Catch`-everything state).

---

## 2. Bank-transfer checkout

**Trigger**: user picks "bank transfer" at checkout.

- `POST /orders` (`paymentMethod: 'bank_transfer'`) → `create_order.handler`.
- `create_order` runs `sfn.start_sync_execution(OrderWorkflow)` directly (no PayPal hop).
- Order is created in `paid` status (workflow assumes payment is real — actual reconciliation is manual).

**Failure points**: workflow synchronous so customer sees the error immediately. No bank-side verification — admin reconciles manually.

---

## 3. PayPal webhook reconciliation

**Trigger**: PayPal sends `PAYMENT.CAPTURE.{COMPLETED,DENIED,REFUNDED}` to `/paypal/webhook`.

- Lambda verifies signature against PayPal's verify-webhook-signature API (best-effort in sandbox).
- Scans Orders by `paypalOrderId` (`FilterExpression`, `Limit=100`).
- Updates `orderStatus + paymentStatus` based on event type.
- Always returns 200 (even for unknown event types or missing orders) so PayPal stops retrying.

**Failure points**: missing `PAYPAL_WEBHOOK_ID` env var → verification skipped in sandbox, blocked in live.

---

## 4. Order status change (admin → customer)

**Trigger**: admin in `/admin` panel changes status.

```mermaid
sequenceDiagram
  participant Admin
  participant API
  participant U as update_order_status
  participant O as Orders DB
  participant A as AuditLog DB
  participant SES

  Admin->>API: PATCH /admin/orders/{id}/status<br/>{status, trackingNumber, carrier, note}
  API->>U: invoke (admin gate)
  U->>O: query orderId-index GSI
  U->>O: SET orderStatus + statusHistory (list_append)
  U->>A: log("order.status_change")
  alt status in {shipped, delivered, returned}
    alt status == shipped
      U->>U: build invoice PDF
      U->>SES: send_raw_email (HTML + PDF)
    else
      U->>SES: send_email (HTML only)
    end
  end
  U-->>Admin: 200 + mailSent + mailError
```

**Side effects**: customer mail (with PDF on shipped), audit row, statusHistory entry.

---

## 5. Refund

**Trigger**: admin clicks "Refund" on a paid order.

- Lookup order via `orderId-index` GSI.
- Reject if already refunded (`orderStatus == "refunded"`).
- If paid via PayPal → POST `/v2/payments/captures/{captureId}/refund`.
- If bank transfer → no PayPal call (admin handles bank op).
- DynamoDB: `orderStatus=refunded`, `paymentStatus=refunded`, `refundedAmount`, `refundedAt`, appended `statusHistory`.
- Customer mail.
- Audit log `order.refund`.

**Failure points**: missing `paypalCaptureId` → 400 with reason. PayPal 5xx → 502, order not updated (idempotent retry).

---

## 6. Newsletter signup → welcome coupon

**Trigger**: visitor submits email in the newsletter widget.

- Validate email regex + length ≤ 200.
- If `Newsletter[email]` exists with a `welcomeCode` → re-send same code.
- Else: mint `WELCOME-XXXXXX` (8 chars, 32-char ambiguity-free alphabet), 60-day expiry, `maxUses=1`, `source: newsletter`, `issuedTo: <email>`.
- Write coupon with `ConditionExpression: attribute_not_exists(code)`.
- Write subscriber row.
- Send welcome email.

**Side effects**: 1 coupon row, 1 subscriber row, 1 email. Failure to send email → subscriber + coupon persist; returns 200 with a delayed-delivery message.

---

## 7. Sign up → confirm → sign in

**Trigger**: user submits `/auth` sign-up form.

```mermaid
sequenceDiagram
  participant U as User
  participant FE
  participant Cog as Cognito

  U->>FE: signUp(email, password, name)
  FE->>Cog: signUp + attributes
  Cog->>U: confirmation email (Cognito sends)
  U->>FE: confirmation code
  FE->>Cog: confirmRegistration(code)
  Cog-->>FE: ok
  U->>FE: signIn(email, password, remember)
  FE->>Cog: USER_SRP_AUTH
  Cog-->>FE: id + access + refresh tokens
  FE->>FE: store via SwitchableCognitoStorage<br/>(local vs session)
  FE->>FE: startIdleWatch (30 min)
```

**Failure points**: weak password rejected by Cognito policy. Wrong confirmation code → resend possible from `AuthService.forgotPassword(...)` flow.

---

## 8. Password reset

**Trigger**: "Passwort vergessen?" link on `/auth`.

- `AuthService.forgotPassword(email)` → Cognito sends a reset code by email.
- User submits code + new password → `AuthService.confirmForgotPassword(email, code, newPassword)`.
- All Cognito-side; no custom Lambda involved.

---

## 9. Product publishing

**Trigger**: admin in `/admin` panel creates product.

- Frontend POSTs to `/products/upload-url` per image → gets a presigned PUT URL → PUTs the image directly to S3.
- Frontend POSTs `/products` with `{name, price, cost, description, category, stock, images: [url, ...]}`.
- `create_product.handler` validates ranges (price ≤ 100k, stock ≤ 10k, ≤ 15 images), generates UUID, writes to DynamoDB.
- Image deletion: `delete_product` removes the row + iterates over `images[]` and `S3 DeleteObject`s each.

---

## 10. GDPR export

**Trigger**: customer clicks "Daten herunterladen" in `/konto`.

- `GET /account/export` → `export_my_data.handler` (30 s timeout).
- Reads Orders (Query by `userId`), OrderFeedback (per-order get), ShopReviews (single get), Wishlist (Query by `userId`).
- Returns one JSON blob containing identity + everything.

**Failure points**: per-table read errors are caught and logged; export proceeds with whatever it has.
