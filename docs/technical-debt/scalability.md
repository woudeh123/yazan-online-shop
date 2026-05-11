# Scalability

For raw numbers see [bottlenecks.md](./bottlenecks.md). This page is the playbook for "what to do when X grows".

## DynamoDB

### Add `paypalOrderId-index` to Orders

- **Trigger**: webhook handler latency creeps past ~500 ms (typically at >5k orders).
- **What**: GSI HASH=`paypalOrderId`, projection ALL.
- **Why**: webhook scan becomes a single-partition Query.

### Add `paymentStatus-createdAt-index` to Orders

- **Trigger**: admin order list takes >2 s at >10k orders.
- **What**: GSI HASH=`paymentStatus`, RANGE=`createdAt`. Projection KEYS_ONLY + a follow-up `BatchGetItem` for the actual rows.
- **Why**: admin queries become bounded, paginated, sorted-by-date.

### Precomputed sales summary

- **Trigger**: `sales_dashboard` >5 s at >50k orders.
- **What**: nightly EventBridge → Lambda → `DailySummary` table keyed by `date`. Dashboard reads N rows for N-day window.
- **Why**: dashboard becomes O(window), not O(orders).

### Soft delete on `Products`

- **Trigger**: any time you need analytics on sold-out SKUs.
- **What**: replace `update_inventory.delete_item` with `update_item SET archived = true`. Filter `archived` out in `list_products`.

## Step Functions

### Express → Standard for human-in-the-loop branches

- **Trigger**: introducing "manual review for orders > €5000".
- **What**: a Standard state machine for review steps; the main flow stays Express.

### Worker concurrency limits

- **Trigger**: a flash sale starts hitting DynamoDB throttling.
- **What**: reserved concurrency on `UpdateInventoryFunction` to smooth bursts; or temporary `PROVISIONED` capacity on the `Products` table.

## API Gateway

### Per-route throttling

- **Trigger**: a scraper hitting `/products` starts to throttle real checkout traffic.
- **What**: per-`RouteSettings` overrides:
  - `/products*` 100 rps
  - `/admin/*` 5 rps
  - `/checkout`, `/orders`, `/paypal/*` keep 25 rps.

### WAF in front of CloudFront + API GW

- **Trigger**: any real abuse attempt.
- **What**: AWS WAF managed rule sets (CommonRuleSet, KnownBadInputs, IP reputation). Attach to both CloudFront and the HTTP API.

## Frontend

### Lazy-load `/admin`

- **Trigger**: TTI on storefront > 2 s.
- **What**: split the admin chunk into a lazy-loaded module. Convert `AppModule` to standalone where feasible.

### Image optimisation

- **Trigger**: product detail page LCP > 2.5 s.
- **What**: produce multiple sizes at upload time (e.g. via Lambda + S3 PutObject trigger); use `<img srcset>`.

### CDN-side image resizing

- **Alternative**: CloudFront Functions or Lambda@Edge to handle `?w=400` query strings.

## SES

### Switch Cognito to send via our identity

- **Trigger**: >50 signups/day, Cognito-default mailer starts to throttle confirmation emails.
- **What**: configure the User Pool's `EmailConfiguration` to use `arn:aws:ses:<region>:<acct>:identity/shop.<domain>`.

### Queue mails

- **Trigger**: SES sending fails intermittently and we want retries.
- **What**: introduce SQS in front of `send_html` / `send_html_with_pdf`; a small consumer Lambda retries with exponential backoff.

## Multi-region (way out)

- DynamoDB Global Tables on `Orders`, `Products`, `Coupons`.
- CloudFront unchanged (global anyway).
- API GW + Lambdas duplicated to a second region, Route 53 latency / failover routing.
- This is **not** needed at our scale; document for completeness.
