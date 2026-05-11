# Event Flow

The system uses **two** event-style channels:

1. **PayPal webhooks** (the only external push into the system).
2. **Step Functions transitions** (internal orchestration; see [workflows.md](./workflows.md)).

There is no EventBridge / SQS / SNS / DynamoDB Streams wired up. Everything else is direct Lambda invocation.

## PayPal events

| PayPal event type           | Backend reaction                                            | Result                                    |
| --------------------------- | ----------------------------------------------------------- | ----------------------------------------- |
| `PAYMENT.CAPTURE.COMPLETED` | `orderStatus=paid`, `paymentStatus=completed`               | OrderWorkflow already triggered by `paypal_capture` — this is a safety net |
| `PAYMENT.CAPTURE.DENIED`    | `orderStatus=payment_failed`, `paymentStatus=failed`        | Admin must reach out to customer manually |
| `PAYMENT.CAPTURE.REFUNDED`  | `orderStatus=returned`, `paymentStatus=refunded`            | Triggered by either admin refund or PayPal-side action |
| any other event             | acknowledged with 200, no state change                      |                                           |

Verification: server-side via `POST /v1/notifications/verify-webhook-signature`. Requires `PAYPAL_WEBHOOK_ID` env var (currently not set by `template.yaml` parameters — verification is best-effort; sandbox warns + proceeds, live blocks with 403 on failure).

## Workflow events (internal)

Express Step Functions emits CloudWatch Logs events for every state transition:

- `ExecutionStarted`
- `TaskStateEntered` / `TaskStateExited`
- `TaskFailed` (with cause, used by `Catch` rules)
- `ExecutionSucceeded` / `ExecutionFailed`

Logs live in `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}` (retention 14 days).

## Sequential "events" inside Lambdas

These are not real events — they're sequential side-effects inside a single Lambda — but worth knowing:

### Admin order status change

```
PATCH /admin/orders/{id}/status
 ├── DynamoDB: SET orderStatus + statusHistory (append-only list)
 ├── AuditLog: order.status_change
 └── SES: shipped|delivered|returned mail (with PDF invoice on shipped)
```

If SES fails the API still returns 200 with `mailSent: false` and `mailError` in the body — admin UI surfaces it so the operator can retry.

### Newsletter signup

```
POST /newsletter/subscribe
 ├── DynamoDB: put coupon (ConditionExpression: attribute_not_exists)
 ├── DynamoDB: put subscriber
 └── SES: welcome mail with the coupon
```

Mail failure → still return 200, but with a `"Mail-Versand verzögert"` message. Subscriber row + coupon row are already saved, so a manual resend is trivial.

### Refund

```
POST /admin/orders/{id}/refund
 ├── PayPal: POST /v2/payments/captures/{captureId}/refund
 ├── DynamoDB: SET orderStatus=refunded + refundedAmount + statusHistory
 ├── SES: refund confirmation mail
 └── AuditLog: order.refund
```

## Where new event types would land

If the shop adds shipping carrier webhooks, abandoned-cart automation, or async background jobs:

- **EventBridge bus** is the natural fit (low cost, integrates with Step Functions and Lambda).
- **DynamoDB Streams** would let "order paid" trigger downstream work without coupling to the workflow.
- **SQS** for retry queues (currently we just retry inside Step Functions, which works for the 5-min Express window).

Don't add these speculatively — wait until there's a concrete second consumer of an event.
