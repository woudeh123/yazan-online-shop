# Security Operations

This is the day-to-day "what do I have to do" companion to
[architecture/security.md](../architecture/security.md), which explains
the *why*.

## Required secrets

GitHub → Settings → Secrets and variables → Actions → **Secrets**:

| Secret | Used by | What it is |
| --- | --- | --- |
| `PAYPAL_CLIENT_ID_DEV` / `_PROD` | SAM deploy | PayPal REST client ID |
| `PAYPAL_CLIENT_SECRET_DEV` / `_PROD` | SAM deploy | PayPal REST client secret |
| `PAYPAL_WEBHOOK_ID_DEV` / `_PROD` | SAM deploy | PayPal webhook subscription ID — **prod deploy fails if missing** |
| `SES_EMAIL_FROM` | mail-sending Lambdas | Verified SES sender address |
| `SELLER_EMAIL` (optional) | feedback / note / ticket notifications | Where seller notifications go (defaults to `SES_EMAIL_FROM`) |
| `FRONTEND_DOMAIN_PROD` | prod deploy | Fallback frontend origin if no custom domain |

`vars.AWS_DEPLOY_ROLE_ARN_DEV` and `_PROD` live under **Variables**, not
Secrets — they are public ARNs, but only the OIDC trust policy lets
this repo assume them.

## Getting / rotating the PayPal webhook ID

The webhook ID is what the Lambda hands to PayPal when asking
"did *you* sign this webhook?". Without it the Lambda fails closed.

1. PayPal Developer Dashboard → My Apps & Credentials → REST API app.
2. Webhooks → "Add Webhook":
   - URL: `https://api.<your-domain>/paypal/webhook`
     (dev URL works the same way against the sandbox app).
   - Subscribe to `PAYMENT.CAPTURE.COMPLETED`, `PAYMENT.CAPTURE.DENIED`,
     `PAYMENT.CAPTURE.REFUNDED`.
3. Copy the **Webhook ID** (looks like `WH-1A2B...-9X8Y...`).
4. Paste into `PAYPAL_WEBHOOK_ID_DEV` (sandbox app webhook) or
   `PAYPAL_WEBHOOK_ID_PROD` (live app webhook).
5. Push to `main` (prod) or open a PR (dev) — the next deploy wires it.

## Rotating PayPal client secret

1. PayPal Developer Dashboard → Credentials → "Generate new secret".
2. Update `PAYPAL_CLIENT_SECRET_PROD` in GitHub Secrets.
3. Re-run the prod deploy.
4. Once green, delete the old secret in the PayPal dashboard.

Same flow for the sandbox secret with `_DEV` suffix.

## Rate-limit reference

`shared.rate_limit` writes to the `yazan-shop-rate-limit-${env}` table.
TTL on `expiresAt` self-cleans the rows.

| Bucket name | Limit | Window | Where it lives |
| --- | --- | --- | --- |
| `auth` | 5 hits | 15 min | `/auth/guest-session` (per-IP + per-email) |
| `newsletter` | 5 hits | 15 min | `/newsletter/subscribe` (per-IP + per-email) |
| `paypal_create` | 10 hits | 5 min | `/paypal/create-order` (per user) |
| `coupon_validate` | 20 hits | 5 min | `/coupons/validate` (per user) |
| `review_submit` | 3 hits | 1 hour | `/reviews` (per user) |
| `feedback_submit` | 5 hits | 1 hour | `/orders/{id}/feedback` (per user) |
| `ticket_create` | 5 hits | 1 hour | `POST /tickets` (per user) |
| `ticket_reply` | 30 hits | 1 hour | `POST /tickets/{id}/messages` (per user) |
| `support_upload` | 20 hits | 1 hour | `POST /tickets/{id}/messages/upload-url` (per user) |

Tune limits in one place: `LIMITS` dict at the bottom of
[`backend/layers/shared/python/shared/rate_limit.py`](../../backend/layers/shared/python/shared/rate_limit.py).

When the limit is hit the client gets `429 Too Many Requests` with a
`Retry-After` header. The frontend should display a friendly "please
slow down" toast — not a generic error.

## Attachment storage

There are two buckets:

| Bucket | What's in it | Who can read it |
| --- | --- | --- |
| `yazan-shop-images-${env}` | Product photos under `products/*`. | Anyone (public S3 read on the `products/*` prefix only). |
| `yazan-shop-attachments-${env}` | Customer-support thread images, admin-todo attachments. | Only via short-lived presigned GET URLs minted by `tickets` Lambda after authn + authz. |

Frontend flow for a private attachment:

1. Server-side: ticket message includes `attachments: ["https://yazan-shop-attachments-prod-….s3.eu-central-1.amazonaws.com/tickets/<userId>/<uuid>/<file>"]`.
2. Frontend extracts the path after `.amazonaws.com/`, calls
   `GET /tickets/attachment-url?key=<that-path>`.
3. Lambda returns a `{ url, expiresIn: 300 }` presigned GET.
4. Frontend uses that URL as the `<img src>`. Cache it for ≤ 300 s.

Admins use `/admin/tickets/attachment-url` and can read any
`tickets/*` key. Customers can only read their own `tickets/{userId}/*`.

## Audit log

Every admin mutation appends a row to `AuditLogTable`. Read it at
`GET /admin/audit?limit=50` (admin-only). Failure to write the audit
row never fails the underlying action — observability must not block
business.

## What to do when you see a 429 spike in CloudWatch

1. Search CloudWatch Logs: `filter @message like "[rate_limit] BLOCKED"`.
2. Each line includes `bucket`, `ip`, and (hashed) `extra` so you can
   tell **what** is being abused and from **where**.
3. If a single IP is hitting `auth` over and over, it's a credential
   stuffing attempt — note the IP for a future WAF rule.
4. If many distinct IPs are hitting `newsletter`/`auth` with different
   emails, it's a bot farm — tighten `LIMITS["auth"]` to e.g. `(3, 15*60)`
   and consider WAF.

## Webhook abuse drill

If `paypal_webhook` logs `signature verification FAILED` repeatedly:

1. Check the IDs in PayPal → Webhooks → "Event logs" match what we got.
2. Confirm `PAYPAL_WEBHOOK_ID_PROD` in GitHub matches the dashboard.
3. If they match and signatures still fail: PayPal could be using a new
   signing cert — the verification API handles that for us, no action
   needed unless the failure rate stays >5 % over 24 h.

## Mail header injection drill

`shared.mail._scrub_header` strips CR/LF from every header value before
SES sees it. To verify after a deploy:

```bash
# Submit a ticket whose subject contains CR/LF:
curl -X POST "$API/tickets" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"subject":"hi\r\nBcc: x@y.com","message":"test","category":"general","priority":"low"}'
```

The seller notification email should arrive with subject `hiBcc: x@y.com`
(one line, no Bcc actually added). If you see a real Bcc, the regression
is in `mail.py`.

## Smoke checks after a deploy

```bash
# Rate-limit table exists with TTL on expiresAt
aws dynamodb describe-time-to-live --table-name yazan-shop-rate-limit-prod \
  --query 'TimeToLiveDescription.TimeToLiveStatus'

# Public bucket policy is locked to products/
aws s3api get-bucket-policy --bucket yazan-shop-images-prod-<acct> \
  --query 'Policy' --output text | jq

# Private attachments bucket has all public access blocked
aws s3api get-public-access-block --bucket yazan-shop-attachments-prod-<acct>

# CloudFront security headers policy is attached
aws cloudfront get-distribution --id <dist-id> \
  --query 'Distribution.DistributionConfig.DefaultCacheBehavior.ResponseHeadersPolicyId'

# Webhook lambda actually has a webhook ID
aws lambda get-function-configuration \
  --function-name yazan-shop-paypal-webhook-prod \
  --query 'Environment.Variables.PAYPAL_WEBHOOK_ID' --output text
```
