# Why Step Functions for Order Processing

## Decision

The post-payment side of the checkout flows through one Step Functions **Express** state machine (`OrderWorkflow`). Four worker Lambdas handle validate-payment, write-order, decrement-inventory, send-confirmation.

## Benefits

- **Explicit state model**. The order lifecycle on the success path is right there in the template — no implicit state spread across services.
- **Retries + catch built-in**. Each task has its own `Retry` and `Catch` config. We don't reinvent backoff inside Lambdas.
- **Compensation states are first-class**. `PaymentFailed`, `CompensatePayment`, `CompensateOrder` are nameable transitions that document the failure modes (even if today they're terminal Fails — see [technical-debt/risks.md](../technical-debt/risks.md)).
- **One Express log stream per execution**. Failures are easy to replay because the input payload is part of the logged event.
- **Express pricing**. Sub-second steps cost cents per million executions; cheaper than custom orchestration via SNS / SQS for our volume.
- **Sync API (`StartSyncExecution`)** is available from `create_order` so the customer sees workflow errors immediately on bank-transfer orders.

## Tradeoffs

- **5-min execution cap** on Express. Plenty for our flow but not for anything that needs human approval. (Use Standard if/when we add a "manual review for orders > €5000" branch.)
- **Workflow definition lives inline in YAML**. Painful to edit at length. If it grows past ~200 lines, extract into a separate file and `Fn::Sub` it in.
- **Workers are coupled by JSON shape**. The payload passed between states is a free-form blob — a typo in a key name fails silently until that worker reads it. (Mitigated by uniform `event.get("Payload", event)` reads.)
- **Two entry points**. Both `create_order` (sync) and `paypal_capture` (async) start the workflow with the same input shape. Drift between them is a real risk — keep `workflow_input` builders aligned.

## Operational implications

- Logs: `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}`, 14-day retention, `INCLUDE_EXECUTION_DATA: true`. Replays are trivial.
- IAM: dedicated role with permissions to invoke **only** the four workers — no `lambda:*` wildcard.
- Express does **not** keep execution history in the Step Functions console for long; rely on CloudWatch for replay past 24 h.

## Limitations / when to revisit

- **Mock-payment shortcut**. `validate_payment.py` accepts `MOCK-` prefixed `paypalOrderId` on non-prod stacks. Useful for integration tests but the test pathway is only as good as this branch.
- **`SendConfirmation` failures swallowed**. We catch them and fall through to `OrderCompleted` so the order isn't blocked on a flaky SES. But that means a silent email outage looks like success — no alarm today.
- **No real compensation logic**. `CompensatePayment` and `CompensateOrder` are Fail states only; the admin must refund manually. Wiring a real refund Lambda into the workflow is the next obvious upgrade.
