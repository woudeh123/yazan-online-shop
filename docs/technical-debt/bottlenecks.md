# Bottlenecks & Future Limits

Performance ceilings to expect at known volume thresholds.

## Catalog scale

| Items in `Products` | Behaviour                                                                                                            |
| ------------------- | -------------------------------------------------------------------------------------------------------------------- |
| ≤ 200 (today)       | `list_products.scan()` returns in <100 ms. Fine.                                                                     |
| 1k                  | Scan still works; payload size ~1–2 MB JSON; SPA chokes if it parses naively.                                        |
| 10k                 | Scans cost real money; SPA cannot render a list this big. Need pagination + GSIs on `category`.                      |

## Order scale

| Orders in `Orders`  | Pain point                                                                                                            |
| ------------------- | --------------------------------------------------------------------------------------------------------------------- |
| ≤ 1k (today)        | Everything works. Admin list scans <1 s.                                                                              |
| 10k                 | Admin `list_orders` scan starts taking seconds. Webhook `scan FilterExpression: paypalOrderId` slows enough to risk PayPal webhook timeout. Sales dashboard scan ~5 s. |
| 100k                | All scans untenable. Need GSIs + nightly precomputed dashboard summary.                                               |

**Action triggers**:
- At ~5k orders, add `paypalOrderId-index` GSI.
- At ~10k orders, replace `Orders.scan()` admin path with paginated `Query` on a `status-createdAt-index` GSI.
- At ~50k orders, precompute the sales dashboard nightly.

## Single Lambda runtime

| Lambda                       | Current avg | Where it'll bite                          |
| ---------------------------- | ----------- | ----------------------------------------- |
| `paypal_create`              | ~600 ms     | PayPal API round-trip dominates           |
| `paypal_capture`             | ~500 ms     | Same                                      |
| `update_order_status` (shipped + PDF) | ~2–4 s | PDF generation (reportlab)               |
| `sales_dashboard`            | ~1–3 s now  | Linear in `Orders` count                  |
| `export_my_data`             | <500 ms     | Per-order get for feedback (linear in user's order count) |

Defaults: 256 MB memory. `sales_dashboard`, `export_my_data`, `update_order_status`, `refund_order`, `export_orders_csv` have 30 s timeout. `update_order_status` raised to 512 MB for reportlab.

## API Gateway throttling

- 25 req/s steady, 50 burst is the **stage default**. Not per-route.
- A scraper hitting `/products` at 30 rps will throttle legitimate `/checkout` traffic until they back off.
- **Fix**: per-route limits, e.g. `/products` 100 rps, `/admin/*` 5 rps.

## SES quotas

- New SES accounts cap at 200 emails/day in the sandbox. Production access raises this — verify with AWS console.
- Each PayPal-completed order sends 2 emails (customer + seller). Each status change can send 1. Each newsletter signup sends 1.
- **Math**: 50 orders/day = 100 confirmation mails + ~50 shipping mails. Comfortably under standard prod limits.

## DynamoDB on-demand capacity

- PAY_PER_REQUEST scales adaptively, but cold tables have a low initial limit (~4k WCU). A flash sale that bursts 100 orders in a minute might see brief throttling on `Orders`.
- **Fix**: temporary switch to provisioned mode with auto-scaling for a known event.

## Step Functions Express

- 5-min execution cap. Today's workflow runs in <10 s. No concern.
- Express **does not retain history** in the SF console past 24h. CloudWatch Logs are the source of truth.

## Cognito

- 50 req/s steady on `InitiateAuth`. Brute-force is implicitly slowed.
- Cognito-emitted email throughput is set per-pool (default 50/24h with Cognito-default mailer; unlimited if pool is wired through your SES identity).
- We use the **default Cognito mailer** — at high signup volume, configure the pool to use our SES identity.

## Front-end bundle

- Single `AppModule`, no lazy loading.
- All features ship in the initial JS bundle.
- **Fix when**: TTI starts hurting the conversion funnel. Lazy-load `/admin` first (huge wins).

## Where the next cliff is

For the typical small-shop trajectory:

1. **Webhook latency** at ~5k orders (add GSI).
2. **Admin listing** at ~10k orders.
3. **Sales dashboard** at ~50k orders.
4. **Catalog scan** at ~1k SKUs.

None of these are at-risk **today**; document the action so we don't forget.
