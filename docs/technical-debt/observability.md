# Observability Debt

What's logged today, what isn't, what to add.

## What we have

- **CloudWatch Logs** per Lambda (default).
- **`OrderWorkflowLogGroup`** with `INCLUDE_EXECUTION_DATA: true`, 14-day retention. Includes input payloads — usable for replay.
- **`print(...)`** scattered through handlers — every error path emits a useful string (e.g. `f"PayPal capture error: {e}"`).
- **`shared.audit`** writes admin actions to `AuditLogTable`. Visible via `GET /admin/audit`.

## What's missing

- **No CloudWatch alarms**. Zero.
- **No metric filters**. We don't surface "PayPal capture error" rate as a metric.
- **No dashboards**.
- **No tracing** (X-Ray not enabled).
- **No frontend error reporting** (no Sentry / Datadog).
- **No SES bounce / complaint feedback loop wired** (DKIM / DMARC are configured but the bounce SNS topic isn't subscribed).
- **No CloudFront access logs**.

## Highest-value alarms to add

In rough priority order — each is a CloudWatch metric filter + alarm pair.

| Signal                                            | Metric source                                          | Threshold                          |
| ------------------------------------------------- | ------------------------------------------------------ | ---------------------------------- |
| Step Functions FAILED execution                   | StepFunctions `ExecutionsFailed`                       | ≥1 in 5 min                        |
| `PayPal capture error` log line                   | Filter on `paypal-capture` log group: `"capture error"`| ≥3 in 5 min                        |
| `Order processing failed` log line                | Filter on `create-order`                               | ≥1 in 5 min                        |
| `Webhook verification FAILED in production` log   | Filter on `paypal-webhook`                             | ≥1 in 1 min                        |
| `Customer email failed` log                       | Filter on `send-confirmation`                          | ≥3 in 15 min                       |
| `update_inventory` ConditionalCheckFailed         | Filter on `update-inventory`: `"Insufficient stock"`   | ≥1 in 5 min (informational)        |
| Any Lambda throttle                               | Lambda `Throttles`                                     | ≥1 in 1 min                        |
| DynamoDB throttling                               | DynamoDB `ThrottledRequests`                           | ≥1 in 1 min per table              |
| API GW 5xx rate                                   | API GW `5xx`                                           | >1% over 5 min                     |
| Cognito federated failed sign-ins                 | Cognito `SignInFailures`                               | spike vs. 1-hour baseline          |

All alarms → SNS topic → email or PagerDuty.

## Recommended dashboards

- **Checkout health**: counts of `/paypal/create-order`, `/paypal/capture-order`, `/orders`; their 5xx rate; Step Function success rate; capture latency p95.
- **Business**: orders/day, revenue/day, AOV (already in `sales_dashboard` but cached daily would be nicer).
- **Auth**: Cognito sign-ins, sign-up confirmations, password resets, failed attempts.
- **Mail**: SES sends per template (would need a custom metric — emit via `print` then metric filter).

## Tracing recommendation

- Enable X-Ray on:
  - `paypal_create`, `paypal_capture`, `validate_payment` (PayPal API latency is the most opaque).
  - Step Functions state machine (`Tracing: ENABLED`).
- Wraps `boto3` + `requests` automatically.

## Frontend observability

- Wire **Sentry** (or any browser error reporter) — even free tier captures uncaught exceptions + source maps.
- Add web-vitals beacon to a single endpoint that writes to a `WebVitals` table or just to CloudWatch via direct metrics.

## Cheaper alternatives

- A weekly "production health" Lambda that scans CloudWatch metrics + sends a Slack/email digest. Trivially small.
- A "stale order" Lambda that finds orders in `paymentStatus = pending` for >24 h and emails the admin.

## What the code already supports

- Every Lambda emits useful `print` strings on the unhappy path. Metric filters can be created without code changes.
- `shared.audit` is one query away from being an alert source (`scan + filter on action`).
- Step Functions logs include the full payload — replay debugging is fast once you find the failed execution.

## Where to start

1. SNS topic + email subscription.
2. The four highest-priority alarms above.
3. X-Ray on the checkout path.
4. Sentry on the SPA.

Everything else is a follow-on once basic alerting catches the next surprise.
