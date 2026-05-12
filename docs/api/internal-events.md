# Internal Events & Workers

Asynchronous / orchestration plumbing that is **not** part of the public OpenAPI surface but still useful for engineers + AI tooling.

## Why this isn't in the OpenAPI spec

The OpenAPI generator ([`backend/scripts/generate_openapi.py`](../../backend/scripts/generate_openapi.py)) only emits operations for Lambdas that have at least one `Events.*.Type == HttpApi`. The functions documented here have **no** HTTP event sources — they are invoked by Step Functions or are pure side-effects of HTTP handlers.

If you need to know which HTTP route ultimately calls one of these workers, follow the arrow from the matching public endpoint in [`/docs/api/`](./).

## Step Functions workers (`backend/src/lambdas/workflow/`)

All four workers are tasks in the `OrderWorkflow` Express state machine. See [/docs/architecture/workflows.md](../architecture/workflows.md) for the state diagram.

| Worker                       | File                                                                                          | Invoked from           | DDB writes                              | Side effects                |
| ---------------------------- | --------------------------------------------------------------------------------------------- | ---------------------- | --------------------------------------- | --------------------------- |
| `validate_payment.handler`   | [`lambdas/workflow/validate_payment.py`](../../backend/src/lambdas/workflow/validate_payment.py) | `ValidatePayment` task | none                                    | PayPal API call             |
| `create_order_record.handler`| [`lambdas/workflow/create_order_record.py`](../../backend/src/lambdas/workflow/create_order_record.py) | `CreateOrderRecord` task | `Orders` (upsert)                       | none                        |
| `update_inventory.handler`   | [`lambdas/workflow/update_inventory.py`](../../backend/src/lambdas/workflow/update_inventory.py) | `UpdateInventory` task | `Products` (conditional decrement / delete), `Orders` (flag on failure) | none |
| `send_confirmation.handler`  | [`lambdas/workflow/send_confirmation.py`](../../backend/src/lambdas/workflow/send_confirmation.py) | `SendConfirmation` task | `Orders` (`confirmationSent` claim)     | SES customer + seller mail  |

**Payload shape**: each worker reads `event.get("Payload", event)`. The contract is the `workflow_input` dict built in [`create_order.py`](../../backend/src/lambdas/orders/create_order.py) and [`paypal_capture.py`](../../backend/src/lambdas/paypal/paypal_capture.py). Keep those two builders aligned.

## Implicit "internal events" fired by HTTP handlers

Several HTTP handlers do work after returning that looks event-ish:

| Trigger                                    | Side effect                                              | Where it lives                                          |
| ------------------------------------------ | -------------------------------------------------------- | ------------------------------------------------------- |
| `POST /orders` (paid via bank transfer)    | `sfn.start_sync_execution(OrderWorkflow)`                | [`create_order.py`](../../backend/src/lambdas/orders/create_order.py) |
| `POST /paypal/capture-order` succeeds      | `sfn.start_execution(OrderWorkflow)` (async)             | [`paypal_capture.py`](../../backend/src/lambdas/paypal/paypal_capture.py) |
| `PATCH /admin/orders/{id}/status`          | SES customer mail (+ PDF on `shipped`), `AuditLog` row   | [`update_order_status.py`](../../backend/src/lambdas/admin/update_order_status.py) |
| `POST /admin/orders/{id}/refund`           | PayPal refund API, SES customer mail, `AuditLog` row     | [`refund_order.py`](../../backend/src/lambdas/admin/refund_order.py) |
| `POST /orders/{id}/feedback`               | SES admin mail (`feedback_admin_email_html`)             | [`create_feedback.py`](../../backend/src/lambdas/orders/create_feedback.py) |
| `PATCH /orders/{id}/note`                  | SES admin mail (`note_admin_email_html`)                 | [`update_order_note.py`](../../backend/src/lambdas/orders/update_order_note.py) |
| `POST /newsletter/subscribe`               | Mints `WELCOME-XXXXXX` coupon, SES welcome mail          | [`newsletter/subscribe.py`](../../backend/src/lambdas/newsletter/subscribe.py) |
| `POST /coupons/validate` (success)         | none (preview only — usage increments only on order create) | [`validate_coupon.py`](../../backend/src/lambdas/coupons/validate_coupon.py) |
| Admin mutations (`coupon.*`, `order.*`, `review.delete`, `newsletter.export`) | `AuditLog` row via `shared.audit.log(...)` | [`shared/audit.py`](../../backend/layers/shared/python/shared/audit.py) |

These are deliberately documented **here** rather than in the OpenAPI spec because they are not part of the request/response contract — they are observable consequences. If a future consumer needs to react to "order paid", route it through EventBridge or DynamoDB Streams; do not add a second consumer inside the workflow.

## What's deliberately **not** present

- **No EventBridge bus** — see [/docs/architecture/event-flow.md](../architecture/event-flow.md).
- **No SQS / SNS** queues. Step Functions Express handles retries inside the 5-min window.
- **No DynamoDB Streams**. The Orders table emits no change events.
- **No scheduled / cron** Lambdas. (Nightly summary jobs are listed as future work in [/docs/technical-debt/scalability.md](../technical-debt/scalability.md).)

If you find yourself wanting one of these, see [decisions/architecture-tradeoffs.md](../decisions/architecture-tradeoffs.md#no-eventbridge--sqs--sns) before adding it.

## Observability

CloudWatch log groups for the workers:

- `/aws/lambda/yazan-shop-validate-payment-${env}`
- `/aws/lambda/yazan-shop-create-order-record-${env}`
- `/aws/lambda/yazan-shop-update-inventory-${env}`
- `/aws/lambda/yazan-shop-send-confirmation-${env}`

State-machine events go to `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}` (14-day retention, `INCLUDE_EXECUTION_DATA: true` so replays are trivial).

Failed executions surface in the Step Functions console under the `OrderWorkflow` state machine. See [/docs/operations/incident-response.md](../operations/incident-response.md#scenario-step-functions-executions-are-failing) for the playbook.

## Cross-references

- Step Functions diagram: [/docs/architecture/workflows.md](../architecture/workflows.md)
- Full end-to-end flows (sequence diagrams): [/docs/features/FLOWS.md](../features/FLOWS.md)
- Public API spec: served from [`swagger.<domain>`](./openapi.md) and [`/openapi.json`](./openapi.md#where-it-lives)
