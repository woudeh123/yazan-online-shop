# Why PayPal (and how)

## Decision

PayPal REST v2 is the only payment processor. We do **server-side create + capture**: the browser uses PayPal's JS SDK to render the button, but the order creation and the capture both go through our Lambdas.

## Benefits

- **No card data ever touches our servers**. We're not in PCI scope.
- **Server-side total computation**. `paypal_create` recomputes subtotal/discount/total from the Products + Coupons tables — a tampered client cannot underpay.
- **Capture-side verification**. `validate_payment` (Step Functions worker) fetches the PayPal order via `GET /v2/checkout/orders/{id}` and requires `status in {COMPLETED, APPROVED}`. The frontend's claim of "I captured!" is not trusted.
- **Webhook reconciliation** for `PAYMENT.CAPTURE.{COMPLETED,DENIED,REFUNDED}` keeps our DB consistent if PayPal handles a state change out-of-band.
- **Refund API native**. `POST /v2/payments/captures/{captureId}/refund` supports partial refunds — admin UI uses this.

## Tradeoffs

- **One processor, one market**. PayPal works well in EU/DE but is not the dominant rail in every market.
- **Bank transfer is manual**. Orders with `paymentMethod: "bank_transfer"` skip PayPal entirely; admin reconciles bank statements by hand.
- **Webhook verification depends on `PAYPAL_WEBHOOK_ID`** env var — not currently wired through SAM parameters. Sandbox is permissive on verification failure; live is strict.
- **Two access-token flows**. Each Lambda that talks to PayPal does its own `client_credentials` exchange. No token caching — eats ~50 ms per invocation on the PayPal path.
- **Currency hard-coded to EUR** in `paypal_create` (`"currency_code": "EUR"`). Adding USD/GBP means changing the breakdown construction and the product price interpretation.

## Operational implications

- `PAYPAL_MODE` is per-stack: `sandbox` (dev) / `live` (prod). Don't mix client IDs across modes.
- Refund Lambda needs the full PayPal credential set (it makes API calls).
- All PayPal calls have explicit `timeout=10` or `15` — boto3 has its own retries, but `requests` does not. Failures bubble up as 502.
- Webhook handler always returns 200 (even on unknown events / missing orders) so PayPal stops retrying.

## Limitations / when to revisit

- **Mock-payment shortcut** (`MOCK-` prefix) in `validate_payment` exists only for tests, gated on `ENVIRONMENT != 'prod'`. Keep it that way.
- **No idempotency on capture**. If the frontend retries `/paypal/capture-order` after a network hiccup, the second call sees `paymentStatus == "completed"` and returns 400. Frontend handles by polling order status.
- **No partial-capture support** in our code — we always capture the full order.
- **Vendor lock-in**: switching to Stripe / Adyen would mean rewriting `paypal_create`, `paypal_capture`, `paypal_webhook`, `refund_order`, and `validate_payment`.
