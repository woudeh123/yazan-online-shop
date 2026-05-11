# Monitoring & Observability

See also [technical-debt/observability.md](../technical-debt/observability.md) for the full gap analysis.

## Current state (as-of repo HEAD)

- **CloudWatch Logs** per Lambda — automatic, no retention configured (so "never expire").
- **Step Functions logs**: `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}`, **14-day retention**, ALL events incl. execution data.
- **AuditLogTable**: every admin mutation is logged here.
- **No CloudWatch Alarms, no Dashboards, no metric filters, no X-Ray, no Sentry.**

## What every operator should know

### Where to look first

| Issue                                | Start here                                                                          |
| ------------------------------------ | ----------------------------------------------------------------------------------- |
| Customer can't checkout              | `/aws/lambda/yazan-shop-paypal-create-prod`, then `-paypal-capture-prod`            |
| Order didn't get a confirmation mail | `/aws/lambda/yazan-shop-send-confirmation-prod`                                     |
| Order status didn't update           | `OrderWorkflowLogGroup` (Step Functions execution data)                             |
| Admin action didn't take             | `/aws/lambda/yazan-shop-<admin-fn>-prod` + `AuditLogTable.scan`                     |
| Webhook problem                      | `/aws/lambda/yazan-shop-paypal-webhook-prod`                                        |
| Refund failed                        | `/aws/lambda/yazan-shop-refund-order-prod`                                          |
| Mail bounce                          | SES console → identity → sending stats                                              |

### Useful Logs Insights queries

**All errors in the last hour across checkout**:
```
fields @timestamp, @log, @message
| filter @message like /error/i or @message like /failed/i
| sort @timestamp desc
| limit 100
```
Run against multiple log groups: `/aws/lambda/yazan-shop-paypal-*` and `/aws/lambda/yazan-shop-create-order-*`.

**Failed Step Functions executions**:
```
fields @timestamp, type, details.cause, details.error
| filter type = "ExecutionFailed"
| sort @timestamp desc
```

**Stale pending orders** (manual DynamoDB query — no metric):
```
aws dynamodb scan \
  --table-name yazan-shop-orders-prod \
  --filter-expression "paymentStatus = :s AND createdAt < :t" \
  --expression-attribute-values '{":s":{"S":"pending"},":t":{"S":"2026-05-09T00:00:00Z"}}'
```

## Recommended alarms (priority order)

| Priority | Alarm                                       | Source                                        | Threshold              |
| -------- | ------------------------------------------- | --------------------------------------------- | ---------------------- |
| P0       | Step Functions FAILED execution             | `AWS/States` `ExecutionsFailed`               | ≥1 in 5 min            |
| P0       | API GW 5xx                                  | `AWS/ApiGateway` `5xx`                        | >1% over 5 min         |
| P0       | DynamoDB throttling                         | `AWS/DynamoDB` `ThrottledRequests` (any table) | ≥1 in 1 min           |
| P0       | PayPal webhook verification failed (live)   | log filter on `paypal-webhook`                | ≥1 in 1 min            |
| P1       | Customer email failed                       | log filter on `send-confirmation`             | ≥3 in 15 min           |
| P1       | Cognito sign-in failure spike               | `AWS/Cognito` `SignInFailures`                | 2× rolling avg         |
| P1       | Lambda error rate                           | per-function `Errors` / `Invocations`         | >5%                    |
| P2       | Out-of-stock refund flag                    | log filter: `Insufficient stock for product`  | ≥1 in 5 min            |
| P2       | SES bounce rate                             | `AWS/SES` `Bounce`                            | >2%                    |

All alarms → SNS topic → email (start cheap, upgrade to PagerDuty / Slack later).

## Recommended dashboards

Two dashboards, both manually buildable in CloudWatch:

**Checkout health**:
- Requests/min on `/paypal/create-order`, `/paypal/capture-order`, `/orders`.
- Their 5xx rate.
- p50/p95/p99 latency.
- Step Functions success/fail count.

**Business**:
- Orders / day (already in `sales_dashboard` — but slow). Could be a metric emitted by `send_confirmation`.
- Revenue / day.
- Top product (last 7 days).
- Refund rate.

## Tracing

X-Ray is not enabled. To turn it on:
- Add `Tracing: Active` to `Globals.Function` in `template.yaml`.
- Enable on the state machine: `TracingConfiguration: { Enabled: true }`.

Highest-value functions to trace:
- `paypal_create`, `paypal_capture`, `validate_payment` (external PayPal latency).
- `update_order_status` (PDF + SES + DDB chain).

## Frontend observability

- No error reporting wired today.
- Recommended: **Sentry** with source maps uploaded during CI.
- Web vitals: optional — `web-vitals` lib + a Beacon endpoint.

## Operational baseline (what "normal" looks like)

Recompute these periodically by manual query and stash here when known:

| Metric                                  | Normal range                  |
| --------------------------------------- | ----------------------------- |
| `/products` p95 latency                 | 100–250 ms                    |
| `/paypal/create-order` p95              | 800–1400 ms                   |
| `/paypal/capture-order` p95             | 700–1200 ms                   |
| Orders/day                              | _fill in once baseline known_ |
| Mail send/day                           | _fill in once baseline known_ |
| 5xx on the public stack                 | <0.1%                         |

When a deploy meaningfully changes these, update this table.
