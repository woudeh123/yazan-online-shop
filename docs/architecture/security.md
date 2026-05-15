# Security Design

The shop handles real customer data, real money via PayPal, and admin actions on inventory. This page summarises every defense layer and where it sits.

## Threat model (assumed)

- Anonymous internet attacker — can hit any public route, can replay any captured request, cannot intercept TLS.
- Authenticated customer — has a valid JWT but may try to access another user's order, double-spend a coupon, tamper with totals.
- Malicious admin — outside scope; admin compromise is mitigated by audit-log and Cognito password policy, not prevented.

## Authentication

- **Cognito User SRP only** — passwords never leave the browser in clear (SRP exchange).
- **`PreventUserExistenceErrors: ENABLED`** — no user-enumeration via login error strings.
- **Token TTLs**: ID/access 1 h, refresh 1 d (intentionally short — see [authentication.md](./authentication.md)).
- **Idle timeout**: 30 min on the frontend.

## API security

- **JWT authorizer at API Gateway** — invalid token = 401 from the gateway, never reaches Lambda code.
- **Per-route opt-out** — only the necessary public routes set `Auth.Authorizer: NONE`. Default is "auth required".
- **API Gateway throttling** — 25 req/s steady, 50 burst on the default stage settings. Account-wide; first line of defense against scrapers.
- **Application rate limiter** — `shared.rate_limit` (DynamoDB fixed-window) layered on top of the gateway throttle. Per-IP + per-email for auth/newsletter, per-user for coupon/paypal/review/ticket/feedback endpoints. See [operations/security.md](../operations/security.md).
- **CORS allow-list** — only the configured frontend domain (dev: + localhost). Prod stack drops `http://localhost:*` entirely so a malicious loopback page can't read prod API responses.

## IAM model

- **Least-privilege per Lambda**. SAM-managed policies (`DynamoDBReadPolicy` / `DynamoDBCrudPolicy` / `S3WritePolicy`) scope each function to exactly the resources it needs.
- **Step Functions role** can invoke only the four named worker Lambdas — no `lambda:*` wildcard.
- **GitHub OIDC** for deploys — no long-lived AWS access keys anywhere. Role ARNs in repo Variables (visible to admins, not in secrets).
- **No `*:*` policies** anywhere in `template.yaml`.

## Payment security

- **Server-side total computation** — `paypal_create.handler` and `create_order.handler` recompute subtotal/discount/total from the Products + Coupons tables. The client's totals are ignored. A tampered client cannot underpay.
- **Coupon validation is centralized** — `shared.coupons` is the single source of truth; the same `discount_for` runs at checkout preview, PayPal-create, and order-create. No diverging discount math.
- **PayPal capture verification** — Step Functions `validate_payment` worker reaches back to PayPal (`GET /v2/checkout/orders/{id}`) and rejects unless status is `COMPLETED|APPROVED`. The user's request body is not trusted.
- **PayPal webhook verification** — `paypal_webhook.handler` calls `POST /v1/notifications/verify-webhook-signature` before mutating state. **Fail-closed in both prod AND sandbox** — missing `PAYPAL_WEBHOOK_ID` → 500, signature mismatch → 403. (`PAYPAL_WEBHOOK_ID` is now a `template.yaml` parameter wired in via `secrets.PAYPAL_WEBHOOK_ID_DEV/PROD`.)
- **Captured-amount equality gate** — `validate_payment` (Step Functions worker) compares the PayPal captured amount and currency against the order total computed server-side. Currency mismatch or >€0.01 diff → workflow fails. A buyer who somehow paid less than the server-priced total cannot proceed to shipping.
- **Refund authorization** — refunds are admin-only; `paypalCaptureId` lookup must succeed; partial-refund amount is bounded by `0 < amount <= order.total`.

## Input validation

- **`shared.validation`** is used at every user-facing write boundary: strict types, length caps, regex for emails / tracking numbers / carriers / channels / dates. `ValidationError` → 400.
- **Numeric inputs** are coerced through `Decimal` to keep DynamoDB happy and avoid float-rounding attacks.
- **Path parameters** are checked too — e.g. `_DATE_RE.match(date)` and `_CHANNEL_RE.match(channel)` in `admin_insights.py`.
- **Length caps**: 32 for coupon codes, 64 for order/PayPal IDs, 120 for names, 200 for street, 500 for status notes, 1000 for review comments, 5000 for product descriptions.

## Output / XSS

- **All HTML mail bodies escape user input** through `shared.mail.esc()` (`html.escape`). Customer name, address, product names, coupon codes — all escaped before interpolation.
- **Angular default escaping** in templates; no `[innerHTML]` of user data in the storefront.

## Database safety

- **`ConditionExpression` guards** for invariants that can't be trusted from the caller:
  - `attribute_not_exists(code)` on coupon create + newsletter coupon mint.
  - `stock >= qty` on inventory decrement.
  - `attribute_not_exists(confirmationSent)` on `send_confirmation` (idempotency).
- **No raw string interpolation** in DynamoDB expressions. All values flow through `ExpressionAttributeValues`. Even the webhook's `paypalOrderId` lookup uses `ExpressionAttributeValues: {":ppid": paypal_order_id}`, never `FilterExpression: f"paypalOrderId = '{...}'"`.
- **`Limit` on scans** with attacker-controllable inputs (webhook handler caps at 100).

## Storage security

- **FrontendBucket** is fully private, served only through CloudFront via OAC sigv4. `BlockPublicAcls / BlockPublicPolicy / IgnorePublicAcls / RestrictPublicBuckets` all true.
- **ProductImagesBucket** is public-read **only for the `products/*` prefix**. Other keys (legacy `tickets/*`, `todos/*`) are no longer anonymously fetchable.
- **AttachmentsBucket** is the new fully-private bucket for customer-support and admin-todo image uploads. The `tickets` Lambda writes uploads here under `tickets/{userId}/{uuid}/{filename}` and serves them through short-lived presigned GETs at `GET /tickets/attachment-url?key=...`. Frontend display flow: receive `imageUrl`, swap for a presigned GET URL, render.
- **CloudFront response-headers policy** — HSTS, X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy strict-origin-when-cross-origin, conservative CSP (self + PayPal + Google Fonts).
- **DynamoDB tables**: `DeletionPolicy: Retain` everywhere — accidental stack delete does not destroy data. `RateLimitTable` is the one exception (TTL-cleaned, safe to recreate).

## Audit trail

`shared.audit.log(...)` writes one row per admin mutation to `AuditLogTable`:
- coupon create / delete
- order status change
- order refund
- newsletter export, CSV export
- shop review delete

Failure is swallowed (`try/except` + `print`) — observability must not block business operations.

## Secrets

- **In CloudFormation**: `PayPalClientId` and `PayPalClientSecret` are parameters with `NoEcho: true` so they don't appear in CloudFormation events.
- **In GitHub Actions**: stored as repo secrets (`PAYPAL_CLIENT_SECRET_PROD`, …). Never echoed in workflow logs.
- **In source**: no secrets. `environment.ts` has a placeholder PayPal client ID (which is a *public* client ID, OK to ship — the secret stays server-side).

## Anti-abuse / anti-spam

- **Newsletter signup is idempotent** — re-subscribing returns the same code; bots can't farm codes by hammering the endpoint.
- **Coupon validation requires auth** (`POST /coupons/validate` checks `get_user_id`) so anonymous bots can't brute-force the code namespace.
- **Code namespace is large** — 8-char `WELCOME-` codes use 32 ambiguity-free alphabet chars (32^6 = 1B combinations).
- **API throttling** — 25 rps default applies to public endpoints too.

## Known gaps (documented in [technical-debt/risks.md](../technical-debt/risks.md))

- No WAF (rate-limiter at the app layer covers the worst cases; WAF is the next step).
- No CloudWatch alarms.
- Cognito hosted-UI sign-in/sign-up itself is throttled by Cognito only — our application limiter covers the bespoke `/auth/guest-session` route, not the Cognito SRP exchange the frontend does directly.
- No CSRF tokens — relying on CORS + bearer-auth header (tokens not stored in cookies, so no traditional CSRF surface).
- "Right to be forgotten" (GDPR Art. 17) is manual.
- Legacy ticket/todo attachments uploaded before AB#23 still live in the public `ProductImagesBucket`; the bucket policy now denies anonymous reads outside `products/*`, but old direct URLs cached by browsers will fail. Frontend swap to presigned GET is required to read them.
