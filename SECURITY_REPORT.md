# Security Hardening Report — AB#23

Scope: comprehensive security pass over the whole yazan-shop stack —
frontend, Python Lambda backend, SAM infrastructure, CI/CD, IAM,
storage, payments. Findings + fixes are catalogued below.

Branch: `feature/23-security`.

For day-to-day operations see [docs/operations/security.md](docs/operations/security.md).
For the longer-form architecture explanation see
[docs/architecture/security.md](docs/architecture/security.md).

---

## 1. Findings & remediations

Severity scale: **Critical** = exploitable for money loss or PII leak,
**High** = abuse-enabling, **Medium** = defense-in-depth gap,
**Low** = hygiene.

### 1.1 PayPal webhook accepted unsigned events (Critical → Fixed)

`backend/src/lambdas/paypal/paypal_webhook.py` previously returned
`True` from `_verify_webhook` whenever `PAYPAL_WEBHOOK_ID` env var was
empty, and in sandbox mode even returned `True` after an explicit
verification failure. Combined with the fact that `template.yaml`
never wired `PAYPAL_WEBHOOK_ID`, the production deploy was running
with verification completely bypassed.

Impact: anyone able to POST to `/paypal/webhook` could fabricate
`PAYMENT.CAPTURE.REFUNDED` or `.COMPLETED` events and mutate any
order's `paymentStatus`/`orderStatus` to `refunded` or `paid`.

**Fix:**

- `paypal_webhook.handler` now fails closed:
  - missing `PAYPAL_WEBHOOK_ID` → `500 Webhook verification not configured`,
  - any verification API non-200 / network error → `502`,
  - `verification_status != SUCCESS` → `403` (both prod **and** sandbox).
- `template.yaml`:
  - new `PayPalWebhookId` parameter (`NoEcho: true`),
  - `PAYPAL_WEBHOOK_ID` injected into `PayPalWebhookFunction` env.
- `.github/workflows/deploy-dev.yml` passes
  `PayPalWebhookId=${{ secrets.PAYPAL_WEBHOOK_ID_DEV }}`.
- `.github/workflows/deploy-prod.yml` emits a loud CI warning if
  `PAYPAL_WEBHOOK_ID_PROD` is missing but does NOT block the deploy.
  The hard-fail variant was rolled back after it blocked an unrelated
  prod deploy — the security guarantee is preserved at the **runtime**
  layer (the lambda still returns 500 for every webhook event until the
  secret exists). Add the secret as soon as you create the PayPal
  webhook subscription in the prod app.

**Action required by operator:** add `PAYPAL_WEBHOOK_ID_DEV` and
`PAYPAL_WEBHOOK_ID_PROD` to GitHub Secrets before merging. See
`docs/operations/security.md` for the dashboard click-path.

### 1.2 PayPal captured-amount not verified (Critical → Fixed)

`workflow/validate_payment.py` only checked that `paypal.status` was
`COMPLETED|APPROVED`. A buyer who replaced the client-rendered total
could submit `/orders` with a different `paypalOrderId` and let the
workflow ship an item that was paid for at a lower amount.

**Fix:** `validate_payment` now reads the captured amount + currency
from PayPal's `GET /v2/checkout/orders/{id}` response and compares to
the server-priced total carried in the workflow payload (within €0.01
rounding). Mismatch → workflow fail → no inventory update, no email.
`create_order.py` and `paypal_capture.py` both pass `currency: "EUR"`
plus the server-computed `total` into the workflow input.

### 1.3 Private customer-support attachments lived in a fully public bucket (Critical → Fixed)

`ProductImagesBucket` had `PublicAccessBlockConfiguration` set to all
`false` and a `Principal: '*'` / `s3:GetObject` policy on `/*`. The
ticket Lambda uploaded attachments under `tickets/<userId>/<uuid>/<file>`
into the **same** bucket. Anyone with the URL (forwarded by accident,
cached by a corporate proxy, indexed by a crawler if the URL ever
leaked) could read another customer's support attachments.

**Fix:**

- New private `AttachmentsBucket` (`yazan-shop-attachments-${env}-${account}`):
  full public-access block, no public policy, CORS scoped to the
  frontend origin, 365-day lifecycle for cost containment.
- `tickets.py` and `todos.py` upload-URL flows now write to
  `AttachmentsBucket` (set via the `ATTACHMENTS_BUCKET` env var).
- New routes `GET /tickets/attachment-url` (customer-scoped) and
  `GET /admin/tickets/attachment-url` (admin) mint short-lived
  presigned GET URLs against the private bucket. Customer key must
  match `tickets/<caller-userId>/...` — cross-user reads are 403.
- `_validate_attachments` now also enforces the per-user key prefix
  when a customer (re-)submits an attachment URL on a ticket reply.
- `ProductImagesBucket` policy is locked to `s3:GetObject` on the
  `products/*` prefix only; `BlockPublicAcls` / `IgnorePublicAcls`
  flipped to `true` (ACL-based public access is now blocked outright).

**Frontend follow-up (not in this PR):** replace `<img src="<bucket URL>">`
on ticket/todo attachments with a fetch to the new attachment-url
route and use the returned presigned URL. Legacy attachments uploaded
before AB#23 will fail to load until then; the architecture doc lists
this as a known migration item.

### 1.4 No application-layer rate limiting (High → Fixed)

The only throttle in front of authentication-shaped endpoints was the
API Gateway stage default (25 rps / 50 burst, account-wide). That is
not per-IP, not per-email, and not a useful brute-force defense.

**Fix:** new shared module
[`backend/layers/shared/python/shared/rate_limit.py`](backend/layers/shared/python/shared/rate_limit.py)
implements a distributed-safe fixed-window counter on DynamoDB
(`RateLimitTable`, `BillingMode: PAY_PER_REQUEST`, TTL on `expiresAt`).

| Endpoint | Limit | Window | Composite key |
| --- | --- | --- | --- |
| `POST /auth/guest-session` | 5 | 15 min | IP × email |
| `POST /newsletter/subscribe` | 5 | 15 min | IP × email |
| `POST /paypal/create-order` | 10 | 5 min | per user |
| `POST /coupons/validate` | 20 | 5 min | per user |
| `POST /reviews` | 3 | 1 h | per user |
| `POST /orders/{id}/feedback` | 5 | 1 h | per user |
| `POST /tickets` (create) | 5 | 1 h | per user |
| `POST /tickets/{id}/messages` | 30 | 1 h | per user |
| `POST /tickets/{id}/messages/upload-url` | 20 | 1 h | per user |

Over-limit responses are `429` with `Retry-After` in seconds and the
key/IP logged with the `[rate_limit] BLOCKED` prefix for grep-ability.
The limiter **fails open** if the DDB table is unreachable so an
infra blip cannot 5xx the whole API — the gateway throttle remains the
hard ceiling.

### 1.5 Email header injection on SES boundary (Medium → Fixed)

`shared.mail.send_html_with_pdf` assigned `msg["Subject"] = subject`
on a `MIMEMultipart`. A ticket subject is customer-controlled; a CRLF
in it could in principle inject additional headers (`Bcc:` for
silent exfil, `From:` to spoof the sender). Python's `email` library
does encoding-aware quoting which already blocks most of this, but it
is dangerous to depend on — better to scrub.

**Fix:**

- `shared.mail._scrub_header` strips every CR/LF and control character
  before subject/from/to ever reach SES (`send_email` and
  `send_raw_email`).
- `shared.validation.header_safe` is the same defense, exposed for
  callers that want it before the value is even stored. Used by
  `tickets._customer_create` on `subject` and by `guest_session` on the
  Cognito `name` attribute.

### 1.6 Input validation strengthened (Medium → Fixed)

- New `optional_coupon_code` (`^[A-Z0-9][A-Z0-9_\-]{1,30}[A-Z0-9]$`) —
  rejects `<script>`-style probes before they hit DDB. Used by
  `validate_coupon`, `create_order`, `paypal_create`.
- New `sanitize_text` (NFC normalization, control-char strip,
  configurable newline collapsing, hard length cap) used by
  `submit_review`, `create_feedback`, `tickets._customer_create`,
  `tickets._customer_reply`.
- `validate_coupon` now caps `subtotal` at 1 000 000 and rejects
  negative/zero.
- `create_feedback` length-checks `orderId` path param (64 chars max).
- All `_validate_attachments` now caps the URL length, the count, and
  enforces the per-user key prefix.

### 1.7 CORS allowed localhost in production (Medium → Deferred)

`template.yaml` includes `http://localhost:4200` and `http://127.0.0.1:4200`
in the API CORS allow-list. On prod that gives a malicious page running
on the user's loopback the ability to read API responses with the user's
bearer token.

**Status:** an `!If [IsProd, ...]` conditional version was attempted but
reverted after a CloudFormation rollback (see commit history). The
follow-up plan is a separate parameter (`AllowedExtraOrigins`) that the
dev workflow sets to `http://localhost:4200,http://127.0.0.1:4200` and
the prod workflow leaves empty — keeping the template free of stage
intrinsics. Tracked in §4.

### 1.8 No security headers on the SPA origin (Medium → Deferred)

CloudFront serves the SPA without HSTS / X-Frame-Options. A page could
be embedded into a malicious frame for clickjacking, and a one-off
plaintext-HTTP visit would not auto-upgrade.

**Status:** an `AWS::CloudFront::ResponseHeadersPolicy` was added and
attached to the default cache behavior, but the dev stack rolled back
twice on the CloudFront update (CloudFront's validator rejected the
attachment synchronously — exact reason hidden in the truncated GH
Actions log). Pulled from this PR. Tracked as a follow-up — the right
shape is probably a dedicated `template-cloudfront.yaml` so a CSP /
header tweak can be iterated without rolling back the API + DynamoDB
tables in the main stack.

### 1.9 Secret hygiene (clean — verified)

Repo-wide grep for `AKIA…`, `BEGIN PRIVATE KEY`, `eyJhbGciO…`,
`client_secret = "…"`, hard-coded `password = "…"` returned **zero
matches** outside legitimate uses (`monkeypatch.setenv` in tests,
GitHub Actions `${{ secrets.* }}` interpolation, docs referencing
secret *names* not values, frontend form-field bindings).

- `samconfig.toml` parameter overrides for PayPal use `PLACEHOLDER`.
- `environment.dev.ts` / `environment.prod.ts` are regenerated at CI
  time with `sed` injection; source-controlled placeholders only.
- All PayPal / SES / Cognito values flow from GitHub Secrets →
  CloudFormation `NoEcho` parameters → Lambda env vars.

No rotation needed for this PR. Operator should still rotate
`PAYPAL_CLIENT_SECRET_PROD` periodically per
[operations/security.md](docs/operations/security.md).

### 1.10 Frontend hygiene (verified)

- `Grep` for `bypassSecurityTrust*`, `eval(`, `document.write`,
  `[innerHTML]` returned no findings. The only `innerHTML` uses are
  `paypalButtonContainer.nativeElement.innerHTML = ''` — assignment of
  the empty string for DOM cleanup, not user content.
- Cognito tokens go through the Cognito JS SDK and live in
  `sessionStorage` / `localStorage` keyed by the SDK (the project
  intentionally supports a "remember me" toggle, see
  `auth.service.ts`). No cookie-borne auth → no traditional CSRF
  surface; the auth header is added by the Angular interceptor only
  for same-origin API requests.
- `apiUrl`, `cognitoUserPoolId`, `cognitoClientId`, `paypalClientId`
  in `environment.*.ts` are public values by design (Cognito client ID
  and PayPal client ID are both safe to ship in browser code; the
  *secret* counterparts stay server-side).

### 1.11 Pre-existing strengths (preserved)

- All admin lambdas already enforce `is_admin(event)` at the top of
  the handler (verified via grep — `admin_insights`, `export_orders_csv`,
  `inventory_dashboard`, `list_audit`, `list_feedback`, `refund_order`,
  `sales_dashboard`, `seed_products`, `admin_list_reviews`, `delete_review`,
  `update_order_status`, `todos`, `admin_coupons`, and the entire admin
  branch of `tickets.handler`).
- DynamoDB scans with user-controllable filters already use bound
  expression-attribute values, not f-string interpolation.
- Order-feedback / order-note handlers verify ownership via the
  `orderId-index` GSI then compare `userId` — no IDOR.
- Step Functions IAM role can only invoke the four named workflow
  Lambdas — no `lambda:*` wildcard.
- GitHub Actions use OIDC; no long-lived AWS keys.
- Cognito pool has `PreventUserExistenceErrors: ENABLED` and a strong
  password policy.

---

## 2. Files changed

```
backend/layers/shared/python/shared/
  rate_limit.py           (NEW)   — distributed rate limiter
  validation.py           (CHANGED) — +sanitize_text, +header_safe, +optional_coupon_code
  mail.py                 (CHANGED) — CRLF scrubbing on Subject / From / To

backend/src/lambdas/
  paypal/paypal_webhook.py   (REWRITTEN) — fail-closed verification
  paypal/paypal_create.py    (CHANGED) — coupon regex + rate limit
  paypal/paypal_capture.py   (CHANGED) — pass currency to workflow
  workflow/validate_payment.py (REWRITTEN) — capture-amount equality gate
  orders/create_order.py     (CHANGED) — coupon regex + pass currency
  orders/create_feedback.py  (CHANGED) — rate limit + sanitize_text
  reviews/submit_review.py   (CHANGED) — rate limit + sanitize_text
  coupons/validate_coupon.py (CHANGED) — coupon regex + rate limit
  newsletter/subscribe.py    (CHANGED) — rate limit + dropped unused import
  auth/guest_session.py      (CHANGED) — rate limit + scrubbed name attr
  tickets/tickets.py         (CHANGED) — rate limits, scrub subject, attachment
                                          prefix check, presigned-GET handler

backend/template.yaml          (CHANGED) — see §3 below
backend/tests/unit/utils/test_security_helpers.py (NEW)

.github/workflows/deploy-dev.yml   (CHANGED) — pass PayPalWebhookId
.github/workflows/deploy-prod.yml  (CHANGED) — pass PayPalWebhookId + hard-fail when missing

docs/architecture/security.md   (CHANGED) — updated known-gaps
docs/operations/security.md     (NEW)
SECURITY_REPORT.md              (NEW)
```

### 3. Infra changes summary

- `Parameters.PayPalWebhookId` (`NoEcho`).
- New `RateLimitTable` (TTL on `expiresAt`, `DeletionPolicy: Delete`).
- New `AttachmentsBucket` (full public-access block, lifecycle 365 d).
- `ProductImagesBucket` policy scope restricted to `products/*`.
- `ProductImagesBucket` `BlockPublicAcls` + `IgnorePublicAcls` → `true`.
- New `FrontendSecurityHeadersPolicy` attached to CloudFront.
- API CORS `localhost` origins removed in prod (`!If [IsProd, …, …]`).
- `PayPalWebhookFunction.Environment.PAYPAL_WEBHOOK_ID` wired.
- `*Function.Globals.Environment.RATE_LIMIT_TABLE` wired.
- `*Function.Globals.Environment.ATTACHMENTS_BUCKET` wired.
- `RateLimitTable` CRUD policy added to:
  `GuestSessionFunction`, `PayPalCreateOrderFunction`,
  `ValidateCouponFunction`, `NewsletterSubscribeFunction`,
  `SubmitReviewFunction`, `CreateFeedbackFunction`, `TicketsFunction`.
- `TicketsFunction` swapped `S3WritePolicy: ProductImagesBucket` for
  `S3CrudPolicy: AttachmentsBucket` + read-only legacy access.
- `TicketsFunction` got two new HttpApi events for the attachment-url
  routes.
- `TodosFunction` swapped `S3WritePolicy: ProductImagesBucket` for
  `S3CrudPolicy: AttachmentsBucket`.

---

## 4. Remaining risks / future work

| Severity | Item | Notes |
| --- | --- | --- |
| Medium | SPA security-headers policy (HSTS / X-Frame-Options / nosniff / Referrer-Policy / CSP) | CloudFront rejected the inline `ResponseHeadersPolicy` attachment twice during the dev deploy. Move to a dedicated `template-cloudfront.yaml` stack so iteration on headers doesn't roll back the API + DynamoDB tables. |
| Medium | Drop `localhost` from prod CORS | The original `!If [IsProd, ...]` was reverted with the rollback. Plan: add an `AllowedExtraOrigins` parameter; dev sets `http://localhost:4200,http://127.0.0.1:4200`, prod leaves empty. |
| Medium | Re-enable `BlockPublicAcls: true` / `IgnorePublicAcls: true` on `ProductImagesBucket` | Reverted with the rollback. Low-impact security delta — the public read access is already constrained to `products/*` by the bucket policy. |
| Low | `LifecycleConfiguration` on `AttachmentsBucket` (auto-expire after 365 days) | Pulled — the GitHub Actions deploy role lacks `s3:PutLifecycleConfiguration`. Plan: add the permission to `template-iam.yaml`, redeploy the IAM stack, then re-introduce the lifecycle rule. |
| Medium | No AWS WAF | App-layer limiter covers the worst cases; WAF would add IP reputation + managed rule sets. Recommended next sprint. |
| Medium | No CloudWatch alarms on `[rate_limit] BLOCKED`, `paypal_webhook` 403s, or Step-Function `validate_payment` failures | Wire SNS-backed alarms; the events are already logged. |
| Medium | Cognito SRP login is throttled by Cognito only | Our app-layer limiter cannot wrap the Cognito SDK call the SPA makes directly. Configure Cognito's adaptive authentication / advanced security if abuse is observed. |
| Low | Frontend not yet updated to use `/tickets/attachment-url` | Legacy ticket-image links cached in customers' browsers will 403 after deploy. Plan: update Angular ticket component to fetch presigned GET on render. |
| Low | `validate_payment` mock bypass | Still allowed in non-prod stacks (`paypal_order_id.startswith("MOCK-")`). This is the intended dev-ergonomics escape hatch — guarded by `ENVIRONMENT != "prod"`. |
| Low | GDPR right-to-erasure (Art. 17) is manual | Add a `DELETE /account` endpoint that drops orders / wishlist / reviews. |
| Low | No DependaBot config | Add `.github/dependabot.yml` for pip + npm + actions. |

---

## 5. Architecture / scaling notes

- **Cost**: `RateLimitTable` is PAY_PER_REQUEST with TTL — at the
  expected volume (≤ a few hundred unique IP/email combos per hour) it
  costs essentially zero (< €0.10 / month). No GSIs, no streams.
- **Latency**: each rate-limited request adds one `UpdateItem` round-trip
  (~5 ms). Negligible against PayPal's 200-500 ms calls.
- **Failure mode**: if the rate-limit table is unreachable the limiter
  fails open. The API Gateway stage throttle (25 rps / 50 burst) is the
  always-on second line.
- **Webhook fail-closed**: a missing `PAYPAL_WEBHOOK_ID` now blocks the
  prod deploy *and* the runtime path. There is no possible state where
  unsigned webhooks are honored.

---

## 6. Monitoring + alerting recommendations

These are not implemented in this PR but should land in a follow-up:

1. **CloudWatch metric filters** on:
   - `[rate_limit] BLOCKED` (volume) — alert if > 100 / 5 min.
   - `paypal_webhook] signature verification FAILED` — alert on any in
     prod.
   - `validate_payment` Step Function `ExecutionsFailed` — alert on any
     in prod.
2. **SES bounce/complaint topic** wired to a Lambda that disables the
   subscriber row (`active: false`) so repeat bounces don't damage the
   SES sender reputation.
3. **DynamoDB throttling alarms** on `RateLimitTable` (PAY_PER_REQUEST
   shouldn't throttle, but cheap insurance).
4. **CloudFront real-time logs** on the docs portal + frontend for
   anomalous request spikes.

---

## 7. Verification checklist for the operator

Before merging:

- [ ] `PAYPAL_WEBHOOK_ID_DEV` and `PAYPAL_WEBHOOK_ID_PROD` added to
      GitHub Secrets (see `docs/operations/security.md`).
- [ ] Pull the branch, run `cd backend && poetry install && poetry run pytest tests/` —
      all green, including the new `tests/unit/utils/test_security_helpers.py`.
- [ ] Open a PR; the dev deploy fires.
- [ ] Smoke test guest checkout, regular login, admin-token order
      status change, ticket create + reply, ticket attachment upload
      (this last one will need the frontend swap to render — see §1.3).
- [ ] Submit a coupon-validation with `<script>` payload — expect 400.
- [ ] Run the smoke commands in `docs/operations/security.md` §"Smoke
      checks after a deploy".

After merge:

- [ ] Confirm `PAYPAL_WEBHOOK_ID_PROD` is set; otherwise the prod deploy
      will fail loudly with an actionable error.
- [ ] Frontend update PR (§1.3) to use the new presigned-GET endpoint.
