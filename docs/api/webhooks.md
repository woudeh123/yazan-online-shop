# Webhooks

External systems that push events into our API.

## Inventory

Today there is exactly **one** webhook: **PayPal**.

| Source | Path                       | Auth                        | Handler                                                 |
| ------ | -------------------------- | --------------------------- | ------------------------------------------------------- |
| PayPal | `POST /paypal/webhook`     | Public + signature verify   | [`lambdas/paypal/paypal_webhook.py`](../../backend/src/lambdas/paypal/paypal_webhook.py) |

The endpoint is tagged `Webhooks` in the OpenAPI spec (overridden in [`operation_metadata.py`](../../backend/scripts/operation_metadata.py)) so it shows up under its own Swagger group separate from the customer-facing `Payments` routes.

## PayPal webhook

### Why it exists

To **reconcile** order state with what PayPal believes. Capture confirmation already happens synchronously in `paypal_capture`, but webhooks are the source of truth for:

- async refunds initiated outside our admin UI,
- declines that arrive after the capture call returned (rare),
- chargebacks downstream of the capture.

### Event types we react to

| Event                          | DynamoDB update                                  |
| ------------------------------ | ------------------------------------------------ |
| `PAYMENT.CAPTURE.COMPLETED`    | `paymentStatus = completed`, `orderStatus = paid` |
| `PAYMENT.CAPTURE.DENIED`       | `paymentStatus = failed`, `orderStatus = payment_failed` |
| `PAYMENT.CAPTURE.REFUNDED`     | `paymentStatus = refunded`, `orderStatus = returned` |
| Any other event                | Acknowledged with 200, no state change           |

### Verification

The Lambda calls PayPal's `POST /v1/notifications/verify-webhook-signature`:

- **Live mode**: failure → `403`. We refuse to process.
- **Sandbox**: failure → logged, processed anyway (so local + dev testing isn't blocked by webhook-config drift).

The verification depends on `PAYPAL_WEBHOOK_ID` being set as a Lambda env var. **It is not currently wired through `template.yaml`'s parameters** — see [technical-debt/risks.md](../technical-debt/risks.md#2-paypal-webhook-verification-half-wired).

### Idempotency

- Status updates are simple `SET` expressions — replays are safe.
- Order lookup is `scan FilterExpression: paypalOrderId = :ppid, Limit=100` (no GSI yet — see [technical-debt/scalability.md](../technical-debt/scalability.md)).
- Always returns 200, even for unknown event types or missing orders, so PayPal stops retrying.

### Sequence

```mermaid
sequenceDiagram
  PayPal->>+API GW: POST /paypal/webhook (no auth)
  API GW->>+Lambda: invoke
  Lambda->>+PayPal: verify-webhook-signature
  PayPal-->>-Lambda: SUCCESS | FAILURE
  alt failure in live
    Lambda-->>API GW: 403
  else
    Lambda->>+Orders: scan by paypalOrderId
    Orders-->>-Lambda: order row
    Lambda->>+Orders: update status
    Orders-->>-Lambda: ok
    Lambda-->>API GW: 200
  end
  API GW-->>-PayPal: 200/403
```

## How to register / re-register the webhook

PayPal-side, in the PayPal Developer Dashboard:

1. Pick the app (sandbox for dev, live for prod).
2. Add a webhook with target URL `https://<api>.execute-api.eu-central-1.amazonaws.com/<env>/paypal/webhook`.
3. Subscribe to `PAYMENT.CAPTURE.*` events.
4. Copy the new `webhook_id` and store it as the SAM parameter `PayPalWebhookId` (still TODO — see risks doc).

## Adding a new webhook source

If you ever wire e.g. a shipping carrier webhook:

1. Add the handler under `lambdas/<group>/<name>.py`.
2. Add the route to `template.yaml` with `Auth.Authorizer: NONE` so the gateway doesn't gate it (the Lambda must implement its own signature verification).
3. Tag the operation as `Webhooks` via `operation_metadata.OPERATIONS[(METHOD, PATH)]["tags"] = ["Webhooks"]`.
4. Set `security: []` on the operation so Swagger UI doesn't try to attach a bearer token.
5. **Always return 200** on success, even for unknown event types — third-party retry policies are not your friend.

## Security checklist for any new webhook

- [ ] Verify the signature server-side. Trust nothing in the body.
- [ ] Reject in live mode if verification fails (`403`). Be lenient in dev/sandbox.
- [ ] Idempotency: writes must be replay-safe (SET, not increment).
- [ ] Rate-limit awareness: the source may retry aggressively if you return 5xx.
- [ ] Don't expose the route in `Authorization: Bearer` security — `security: []` only.
- [ ] Log enough to replay (event type + correlation id), **not** PII.
