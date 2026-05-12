# Production Health Checks

Periodic checks to run against the prod stack. Mostly manual today; automatable.

## Daily

- [ ] Open `https://shop.<domain>` in incognito. Storefront renders, products visible.
- [ ] Sign in as the dev/admin test user. JWT attached to outbound calls. `/admin` accessible.
- [ ] Scan the Step Functions console — no `FAILED` executions in the last 24h.
- [ ] Spot-check 2 random recent orders via `/admin?order=<id>` — `statusHistory` looks reasonable.

## Weekly

- [ ] SES sending stats — bounce <2%, complaint <0.1%.
- [ ] Cognito sign-in failure rate roughly steady.
- [ ] Lambda error counts roughly steady (per-function `Errors` metric).
- [ ] DynamoDB item counts growing as expected (Orders, Products).
- [ ] Coupon table — any stuck `usedCount` that's clearly wrong (caught by admin → can reset).

## Monthly

- [ ] Cost: AWS Cost Explorer slice by service. Confirm CloudFront + DynamoDB + Lambda are the top 3; flag if any service has tripled.
- [ ] CloudFront cert expiry — should be ≥30 days out.
- [ ] Cognito MAU growth.
- [ ] Run `pytest` locally to confirm tests still pass.
- [ ] Skim `AuditLogTable` — any unusual admin activity?
- [ ] Review `docs/technical-debt/` — has anything moved up in priority?

## Quarterly

- [ ] Rotate `PAYPAL_CLIENT_SECRET_PROD` in GitHub secrets (and PayPal dashboard). Run a deploy. Smoke test.
- [ ] Review IAM policies — anything granted that's no longer needed?
- [ ] Re-verify SES domain identity isn't approaching mailbox-quota.
- [ ] DR test — restore Orders from PITR (currently NOT enabled — enabling it is part of this exercise).

## Smoke flow (any time something's off)

1. Storefront loads — `/`, `/products`, `/products/<id>`.
2. Login works — Cognito returns tokens.
3. Add to cart, checkout to PayPal-button render.
4. (Optional, controlled) Place €1 order — refund.

## Quick health queries

### Stale pending orders (>24h)

```bash
aws dynamodb scan \
  --table-name yazan-shop-orders-prod \
  --filter-expression "paymentStatus = :p AND createdAt < :t" \
  --expression-attribute-values "{\":p\":{\"S\":\"pending\"},\":t\":{\"S\":\"$(date -u -d '24 hours ago' +%Y-%m-%dT%H:%M:%SZ)\"}}" \
  --select COUNT
```

### Orders needing manual refund

```bash
aws dynamodb scan \
  --table-name yazan-shop-orders-prod \
  --filter-expression "orderStatus = :s" \
  --expression-attribute-values '{":s":{"S":"needs_refund_out_of_stock"}}' \
  --select COUNT
```

If this is ever >0 → see [incident-response.md](./incident-response.md#scenario-step-functions-executions-are-failing).

### Recent admin actions

```bash
aws dynamodb scan \
  --table-name yazan-shop-audit-prod \
  --max-items 50
```

### Step Functions failed executions (last 24h)

```bash
aws stepfunctions list-executions \
  --state-machine-arn $(aws cloudformation describe-stacks --stack-name yazan-shop-prod --query 'Stacks[0].Outputs[?OutputKey==`OrderWorkflowArn`].OutputValue' --output text) \
  --status-filter FAILED \
  --max-items 20
```

## Action when something's off

- One bad signal: investigate.
- Multiple correlated signals: see [incident-response.md](./incident-response.md).
- Always note findings in `docs/postmortems/` if it required intervention.

## Automating these checks

The "Daily" and "Weekly" lists are great candidates for a small `health-check` Lambda triggered by an EventBridge schedule, posting results to email or Slack. Not built today; high ROI when added.
