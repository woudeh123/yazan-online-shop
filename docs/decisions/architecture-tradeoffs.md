# Architecture Tradeoffs — Summary

A short tour of the **most consequential** trade-offs already baked into the system. Most are deliberate; some are deferred-debt; all are reversible if traffic patterns change.

## Single AWS account, single region

- **Pro**: simple billing, simple IAM, low op overhead.
- **Con**: no DR. A regional eu-central-1 outage = shop is down. No multi-region replication on DynamoDB.
- **Revisit when**: revenue justifies a warm-standby region.

## SAM template is one big YAML

- **Pro**: a single `sam deploy` provisions everything; CloudFormation handles drift.
- **Con**: `backend/template.yaml` is ~1700 lines. SES + DNS records bloat it most. Lambdas-and-routes pattern is hard to read at a glance.
- **Revisit when**: nested stacks become a clearer win than one big template (probably never for this size).

## Per-Lambda CodeUri, shared layer for utilities

- **Pro**: small deploy packages, easy IAM scoping.
- **Con**: changes to shared layer rebuild the layer + redeploy every function. Minor — SAM handles it.

## DynamoDB with `scan()` in several places

- **Pro**: simplest possible read path; no GSI maintenance until needed.
- **Con**: `list_products`, `recent_sales`, admin `list_orders`, `sales_dashboard`, `paypal_webhook` lookup are all scans. Cost scales with table size, not query size.
- **Revisit when**: any single table exceeds ~10k items.

## Two PayPal entry points (`paypal_capture` and `create_order`)

- **Pro**: bank-transfer and PayPal flows share the same Step Functions workflow.
- **Con**: workflow input shape has to stay aligned in two places. Drift is a real risk if PayPal flow gets a new field.
- **Mitigate**: lift `workflow_input` construction into `shared/orders.py` (not done yet).

## Step Functions definition inlined in YAML

- **Pro**: one source of truth; no separate JSON.
- **Con**: editing is painful past a few states. We already have 4 states + 3 catches; hard to add more without losing track.
- **Revisit when**: workflow grows past ~6 states.

## Admin frontend is one monolithic component

- **Pro**: easy to find any admin action.
- **Con**: `admin.component.ts` mixes orders, products, coupons, reviews, ad spend, goals, audit. Hard to test, hard to onboard.
- **Revisit when**: any admin sub-feature needs its own route or guard.

## No EventBridge / SQS / SNS

- **Pro**: fewer moving parts. Synchronous flows are easier to reason about.
- **Con**: extending the post-payment flow with a second consumer (e.g. analytics push) means modifying the workflow. No pub-sub.
- **Revisit when**: we have a second async consumer of "order paid".

## CloudFormation `Retain` on every DynamoDB table

- **Pro**: bullet-proof against accidental data loss on stack drop.
- **Con**: re-creating a stack from scratch requires manual orphan-table cleanup. Stack delete in dev is non-trivial.

## Best-effort audit + best-effort emails

- **Pro**: a flaky SES / DDB never blocks the business operation.
- **Con**: silent failures. We don't currently alarm on audit-write failures or `mailSent: false`.
- **Mitigate**: add CloudWatch metric filters once monitoring stack is in (see [operations/monitoring.md](../operations/monitoring.md)).

## No SSR for the SPA

- **Pro**: deploy is `s3 sync`. No Node server in prod.
- **Con**: SEO is meta-tag-driven only. Bots that don't run JS see a stub.
- **Revisit when**: SEO bounce rate becomes a measurable problem.

## Two SES domain identities (apex + `shop.<domain>`)

- **Pro**: emails come from `shop.<domain>` so the apex stays clean for the user; DKIM/SPF/DMARC are isolated.
- **Con**: more DNS records to babysit; conditional creation only on prod stack avoids dev/prod conflict but is easy to misconfigure.

## German password / email copy mixed with English code

- **Pro**: customer-facing copy is German (target market); engineering is English.
- **Con**: copy is hard-coded in handlers (`"Code nicht gefunden."`). i18n framework absent.
- **Revisit when**: adding a second target language.

## Bottom line

These trade-offs are right-sized for the **current** stage: small catalog, low order volume, single founder/dev, EU-only. Most "what about scale?" answers are: *we'll know when we get there, and the change is mechanical.* The two debts that hurt before scale are **observability** and **test coverage on Tier 1**.
