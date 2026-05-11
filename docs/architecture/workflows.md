# Workflows (Step Functions + Async Flows)

The only state machine in the system is **OrderWorkflow** (Express). Everything else that looks asynchronous is either a webhook handler or a best-effort fire-and-forget call inside a Lambda.

## OrderWorkflow

```mermaid
stateDiagram-v2
  [*] --> ValidatePayment
  ValidatePayment --> CreateOrderRecord: success
  ValidatePayment --> PaymentFailed: any error (after 3 retries)
  CreateOrderRecord --> UpdateInventory: success
  CreateOrderRecord --> CompensatePayment: any error (after 2 retries)
  UpdateInventory --> SendConfirmation: success
  UpdateInventory --> CompensateOrder: any error
  SendConfirmation --> OrderCompleted
  SendConfirmation --> OrderCompleted: catch errors (non-fatal)
  OrderCompleted --> [*]
  PaymentFailed --> [*]
  CompensatePayment --> [*]
  CompensateOrder --> [*]
```

Definition: inline in `backend/template.yaml` (`OrderWorkflowStateMachine.DefinitionString`). State machine type: **EXPRESS** (sub-second, 5-min max). Logs: `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}` (retention 14 days, ALL events incl. data).

### States

| State              | Worker Lambda                          | Retries                                  | Catch → next         |
| ------------------ | -------------------------------------- | ---------------------------------------- | -------------------- |
| `ValidatePayment`  | `workflow/validate_payment.handler`    | 3, 2s, backoff 2.0                       | `PaymentFailed`      |
| `CreateOrderRecord`| `workflow/create_order_record.handler` | 2, 2s, backoff 2.0                       | `CompensatePayment`  |
| `UpdateInventory`  | `workflow/update_inventory.handler`    | none                                     | `CompensateOrder`    |
| `SendConfirmation` | `workflow/send_confirmation.handler`   | none                                     | falls through to `OrderCompleted` (mail failure must not break the order) |

### Triggers

Two entry points start the workflow with the same input shape:

1. **`paypal_capture.handler`** (regular execution via `sfn.start_execution`) after a successful PayPal capture.
2. **`create_order.handler`** (synchronous via `sfn.start_sync_execution`) — used when the order is paid via bank transfer or when the client already has a captured `paypalOrderId`.

Input shape (`workflow_input` in `create_order.py`):
```json
{
  "orderId": "<uuid>",
  "userId": "<cognito sub>",
  "items": [...],
  "customer": {...},
  "subtotal": 0,
  "discount": 0,
  "couponCode": "STR" | null,
  "shipping": 0,
  "total": 0,
  "paymentMethod": "paypal" | "bank_transfer",
  "paypalOrderId": "STR" | null,
  "userEmail": "STR",
  "createdAt": "ISO"
}
```

### Compensation semantics (current behavior)

`CompensatePayment` and `CompensateOrder` are currently **terminal Fail states** — they only document intent. There is no auto-refund Lambda wired up; the operator is expected to find the failed execution in CloudWatch / Step Functions console and trigger a refund manually via the admin UI (`POST /admin/orders/{id}/refund`).

`update_inventory.handler` does mark the order with `orderStatus = needs_refund_out_of_stock` and `inventoryError = <reason>` when the conditional decrement fails, so the admin order list surfaces it.

See [technical-debt/risks.md](../technical-debt/risks.md) for the gap.

### Worker details

- **`validate_payment.py`** — Fetches the PayPal order, requires `status in {COMPLETED, APPROVED}`. Supports a `MOCK-` prefix on non-prod stacks to skip the real PayPal call (used by integration tests).
- **`create_order_record.py`** — Upserts the order via `UpdateExpression` with `if_not_exists(createdAt, ...)` so re-running doesn't clobber the original timestamp. Coerces all floats to `Decimal` (DynamoDB rejects floats).
- **`update_inventory.py`** — `ConditionExpression: stock >= qty` so we never go negative. If `new_stock <= 0` we **delete** the product (out-of-stock products vanish from the catalog).
- **`send_confirmation.py`** — Two emails per success (customer + seller). Customer mail is gated by an atomic `attribute_not_exists(confirmationSent)` claim so workflow re-runs can't double-send.

## Async / fire-and-forget flows

### PayPal webhook

```mermaid
sequenceDiagram
  PayPal->>API: POST /paypal/webhook
  API->>WebhookFn: invoke (no auth)
  WebhookFn->>PayPal: verify-webhook-signature
  alt verified
    WebhookFn->>OrdersTable: scan by paypalOrderId (Limit=100)
    WebhookFn->>OrdersTable: update paymentStatus + orderStatus
  end
  WebhookFn-->>API: 200
```

Event types handled:
- `PAYMENT.CAPTURE.COMPLETED` → `paymentStatus=completed`, `orderStatus=paid`
- `PAYMENT.CAPTURE.DENIED`   → `paymentStatus=failed`,    `orderStatus=payment_failed`
- `PAYMENT.CAPTURE.REFUNDED` → `paymentStatus=refunded`,  `orderStatus=returned`

Idempotent: updates are simple SET expressions.

### Admin order status change

```mermaid
sequenceDiagram
  Admin->>API: PATCH /admin/orders/{id}/status<br/>{status: "shipped", trackingNumber, carrier, note}
  API->>UpdateOrderStatusFn: invoke
  UpdateOrderStatusFn->>OrdersTable: query orderId-index GSI
  UpdateOrderStatusFn->>OrdersTable: SET orderStatus + statusHistory
  UpdateOrderStatusFn->>Audit: log("order.status_change", ...)
  alt status in {shipped, delivered, returned}
    alt status == shipped
      UpdateOrderStatusFn->>InvoiceBuilder: build PDF
      UpdateOrderStatusFn->>SES: send_raw_email + PDF attachment
    else
      UpdateOrderStatusFn->>SES: send_email (HTML only)
    end
  end
  UpdateOrderStatusFn-->>API: 200 + mailSent + mailError
```

Status lifecycle: `pending → paid → shipped → delivered → returned` (with `cancelled` and `refunded` as terminal off-paths).

### Refund

`refund_order.py` is fully synchronous: PayPal refund API → DynamoDB update → customer email → audit log. No Step Function. Failure modes:
- Missing `paypalCaptureId` → 400 (manual bank op required).
- PayPal returns 4xx/5xx → 502, order not updated.
- Already refunded → 400 (idempotent guard via `orderStatus == "refunded"`).

### Newsletter signup → coupon

`newsletter/subscribe.py`:
1. Validate email.
2. If subscriber exists and has a `welcomeCode` → re-send the same code (no farming).
3. Else: mint `WELCOME-XXXXXX` (8 chars, ambiguity-free alphabet), 60-day expiry, single-use, `source: newsletter`, `issuedTo: <email>`.
4. Write coupon (with `attribute_not_exists(code)` guard) → write subscriber → send mail.
5. If mail fails: subscription persists, returns 200 with `"Mail-Versand verzögert"` message.

## Workflow monitoring

- CloudWatch Logs Insights query for failed executions:
  ```
  fields @timestamp, type, details.error
  | filter type = "ExecutionFailed"
  | sort @timestamp desc
  ```
- Step Functions console → state machine → executions list filtered by status `FAILED`.
- Express logs include execution data so the input payload is replayable.
