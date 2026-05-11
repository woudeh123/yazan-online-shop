# Cost Optimization

The shop is cheap today (probably <$20/mo at <1k orders/mo). These are the levers if costs spike.

## Where cost actually comes from

| Service                | Cost driver                                                      |
| ---------------------- | ---------------------------------------------------------------- |
| **CloudFront**         | Bytes out + requests. PriceClass_100 minimises edge cost.        |
| **API Gateway HTTP**   | $1 per million requests (cheap).                                 |
| **Lambda**             | GB-seconds + request count. arm64 is ~20% cheaper than x86.      |
| **DynamoDB on-demand** | $1.25 per million writes, $0.25 per million reads. Storage is ~$0.25/GB. |
| **S3**                 | ~$0.023/GB storage. Product images dominate.                     |
| **SES**                | $0.10 per 1,000 emails.                                           |
| **Cognito**            | First 50k MAU free, then $0.0055/MAU.                            |
| **Step Functions Express** | $1.25 per million state transitions.                         |

## Quick wins

### Reduce `scan()` cost on hot paths

- Already detailed in [bottlenecks.md](./bottlenecks.md). Each scan is N reads — even with on-demand pricing this stings as N grows.
- **Action**: GSIs (`paypalOrderId-index`, `paymentStatus-createdAt-index`).

### Cache product images at CloudFront

- Add a second cache behavior for `ProductImagesBucket` so the same image isn't re-fetched on every page view.
- Or: serve images **via** the same CloudFront distribution with a `/images/*` path mapping to the images bucket as a second origin.

### Use Lambda arm64 (already done)

- All Lambdas declare `Architectures: [arm64]` in `template.yaml:58`. Keep it that way.

### Reduce Lambda memory where defaults are too generous

- Most Lambdas use 256 MB. Profile cold/warm starts; some (e.g. `list_products`, simple reads) could drop to 128 MB.
- Saves cents per million invocations.

### Reduce log retention

- Default CloudWatch retention is "never expire". Set per-log-group retention to 14 days (matches `OrderWorkflowLogGroup`).
- Saves storage cost as the shop grows.

### Image storage in S3

- Implement a lifecycle policy on `ProductImagesBucket`:
  - Transition objects older than 90 days to STANDARD_IA.
  - Delete objects no longer referenced by any product (via a periodic Lambda).

## Medium-term wins

### Precomputed sales summary

- `sales_dashboard.handler` scans **three** tables per call. Each admin dashboard refresh costs (orders + products + ad-spend + goals) RCUs.
- A nightly summary makes the dashboard query 30 rows, not 30k.

### Per-route API GW throttling

- A scraper hitting `/products` at scale costs RCUs on the `Products` scan. Throttling caps the bill.

### Newsletter coupon hygiene

- `WELCOME-` coupons live forever (unless `expiresAt` cleanup runs). Add a weekly Lambda to delete expired coupons (low priority — DDB storage is cheap).

### Cognito custom email template

- The default Cognito mailer is included for free up to 50/day. If signups blow past that, route through SES on our verified identity — that's $0.10 per 1,000 emails.

## "Don't bother" cost levers

These are commonly suggested but not worth the effort at our scale:

- **DynamoDB Provisioned vs On-Demand**: on-demand is fine at <$5/mo of DDB cost. Switch only if predicted RCU/WCU goes up an order of magnitude.
- **Compression on Lambda responses**: API GW HTTP API handles gzip automatically.
- **CloudFront Origin Shield**: adds cost; only worth it at hundreds of req/s.
- **Reserved capacity** anything: traffic too variable.

## How to actually monitor cost

- **Cost Explorer** — filter by tag. Add `Environment: dev|prod` tags via SAM globals (currently none — easy win).
- **Budgets** — set a $50/mo budget per stack with an 80% alert.
- **AWS Cost Anomaly Detection** is free; turn it on for the account.

## Tagging recommendation

In `template.yaml`'s `Globals.Function`:

```yaml
Tags:
  Project: yazan-shop
  Environment: !Ref Environment
```

Apply the same to DynamoDB tables. Lets Cost Explorer slice by environment.
