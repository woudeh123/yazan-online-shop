# OUDEH Shop — Feature & Capability Sheet

A premium-laptop e-commerce platform built on AWS Serverless. Single
codebase, single-region (eu-central-1), production-ready.

---

## Customer experience

- **Product catalog** — browsing, detail page, related-product suggestions, recently-viewed carousel.
- **Cart** — localStorage-backed, survives page reload.
- **Guest checkout** — buy without a visible registration step (account is auto-provisioned in the background).
- **Full PayPal checkout** — server-priced totals, capture-amount verification, refunds.
- **Bank-transfer checkout** — alternative to PayPal, with admin reconciliation.
- **Discount codes** — percent or fixed-amount, expiry + per-code usage cap, server-side re-validation.
- **Newsletter signup** — issues a single-use welcome coupon (idempotent: re-subscribing re-sends the same code).
- **Wishlist** — per-user, synced server-side via DynamoDB.
- **Customer reviews** — Trustpilot-style shop ratings + per-order star feedback.
- **Order notes** — customer can leave a free-form note on any order (delivery instructions, follow-ups); seller is notified by email.
- **Support tickets** — full inbox: subject, category, priority, threaded replies, image attachments, status workflow (open → in-progress → waiting → resolved → closed).
- **Order tracking emails** — shipped / delivered / returned, with carrier-aware deep-links (DHL, DPD, Hermes, UPS, GLS, FedEx).
- **Account export** — GDPR Art. 15 data export (orders, feedback, reviews, wishlist) as one downloadable JSON.
- **Multi-language UI** — German default, English available, persisted per user.
- **Dark mode** — explicit toggle, OS-preference fallback.
- **Cookie banner + legal pages** — Impressum, Datenschutz, AGB, Widerrufsbelehrung.
- **Privacy-aware Google Analytics 4** — page views, product views, add-to-cart, begin-checkout, purchase events. Loads only after explicit "Accept all" — no GA cookie set, no `googletagmanager.com` request until consent. IP-anonymized; ad-personalization flags off by default. See [docs/operations/analytics.md](docs/operations/analytics.md).
- **Trust badges + social proof** — recent-sales ticker on the storefront.
- **Mobile + desktop responsive** — Angular Material-style breakpoints.
- **PWA-friendly** — CloudFront-cached SPA shell, SPA fallback on 403/404.

---

## Admin experience

- **Product management** — full CRUD with S3 presigned image upload, validated MIME types.
- **Order management** — list, expand, status transitions, refunds, customer notes visible inline.
- **Sales dashboard** — revenue, orders, AOV, blended ROAS against logged ad spend, monthly goals.
- **Inventory dashboard** — per-SKU on-hand + restock/sale recommendations, CSV export.
- **Ad-spend tracking** — manual logging by date × channel.
- **Monthly goals** — revenue/order targets, dashboard tracks attainment.
- **Personal admin to-do list** — tasks, reminders, notes with optional image attachments (private bucket).
- **Coupon management** — create / list / delete, with expiry + usage cap.
- **Support inbox (admin side)** — see every customer ticket + internal admin-only tickets, reply, change status/priority.
- **Review moderation** — list all reviews, delete with audit trail.
- **CSV order export** — admin downloads a flat CSV for accounting.
- **Audit log** — every admin mutation (status change, refund, coupon CRUD, review delete) is recorded immutably with actor + timestamp.
- **Newsletter subscriber export** (admin-only).
- **API docs portal** — Swagger UI at `swagger.<domain>` / `swagger-dev.<domain>`, auto-generated from the deployed routes.

---

## Payments & money flow

- **PayPal REST v2** integration (sandbox + live), Subscribed to `PAYMENT.CAPTURE.COMPLETED / DENIED / REFUNDED` webhooks.
- **Server-side total computation** — client totals are *never* trusted; price + discount math runs on the backend against the live product + coupon tables.
- **Capture-amount equality gate** — Step Functions worker verifies PayPal actually charged the customer the server-computed total (currency + amount, €0.01 tolerance) before shipping is triggered.
- **Webhook signature verification** — fail-closed in both prod and sandbox; deploy hard-fails if the webhook ID secret isn't wired.
- **Admin-initiated refunds** — full or partial, with audit log and PayPal capture-id traceability.
- **Idempotent order processing** — Step Functions orchestrates Payment → Inventory → Email; each step retries and compensates on failure.

---

## Security highlights

- **Cognito authentication** — SRP-only (passwords never leave the browser unhashed), enforced password policy, short token TTLs, idle logout.
- **No user enumeration** on login (`PreventUserExistenceErrors`).
- **JWT authorizer at API Gateway** — invalid tokens never reach Lambda code.
- **Admin gate** on every `/admin/*` route — Cognito group check, not just a frontend hide.
- **Application-layer rate limiting** — distributed DynamoDB sliding-window limiter on auth, newsletter, coupon, paypal-create, review, feedback, ticket-create/reply/upload endpoints. 5/15-min on auth-shaped routes; per-IP + per-email composite keys.
- **API Gateway throttling** — 25 req/s, 50 burst, account-wide ceiling.
- **CORS allow-list** — only the configured frontend origin, no wildcards.
- **Strict input validation** — types, length caps, regex on coupons / tracking numbers / carriers; control-character stripping; Unicode NFC normalization.
- **Output encoding** — every HTML email body uses `html.escape`; Angular default escaping on all storefront templates.
- **Email header-injection defense** — CR/LF and control characters scrubbed from Subject / From / To before SES sees them.
- **DynamoDB safety** — no string interpolation in expressions, bounded scan limits, `ConditionExpression` invariants (stock, idempotency, uniqueness).
- **Private support attachments** — separate, fully-private S3 bucket, served via short-lived presigned GETs, per-user key-prefix enforced.
- **Public product images** — scoped to `products/*` prefix only.
- **Secrets via SSM + GitHub Secrets** — none in source; CloudFormation `NoEcho` parameters; OIDC for deploys (no long-lived AWS keys).
- **Comprehensive audit trail** — every admin mutation appended to a tamper-resistant log table.
- **GDPR-ready** — data export endpoint live; deletion process documented.
- **HTTPS-only** — CloudFront enforces `redirect-to-https`, TLS 1.2+.

---

## Infrastructure & operations

- **100 % serverless** — AWS Lambda (arm64), DynamoDB on-demand, S3, CloudFront, Step Functions, Cognito, SES. No always-on compute, no idle cost.
- **Auto-scaling** — every component scales to zero and back up automatically.
- **Multi-environment** — separate `dev` and `prod` stacks driven by the same template; per-env secrets in GitHub.
- **CI/CD via GitHub Actions** — PR → dev deploy, merge → prod deploy. OIDC-federated AWS access, no static keys.
- **Custom domain support** — Route 53 + ACM (us-east-1), wildcard cert reused across frontend + docs portal.
- **Point-in-time recovery on every DynamoDB table** — 35-day continuous backup.
- **AWS Backup** — weekly snapshots retained 90 days (separate stack so backup config can change independently).
- **`DeletionPolicy: Retain`** on every data table — accidental stack delete cannot destroy data.
- **Step Functions order workflow** — Payment → Order Record → Inventory → Email, with retries, catch-all compensators, and 14-day execution log retention.
- **CloudWatch logs** on every Lambda, structured prefix per subsystem for easy `filter` queries.
- **API docs portal** — OpenAPI 3.1 spec auto-generated from the deployed template, hosted on its own CloudFront distribution.
- **`docs/`** — architecture, conventions, operations, decisions, testing — kept current with the code.

---

## What's deliberately not in scope (yet)

- AWS WAF (the application-layer rate limiter covers the worst cases).
- CloudWatch alarms (events are logged, alarms are a follow-up).
- Strict Content-Security-Policy header (the structural headers — HSTS / X-Frame-Options / nosniff / Referrer-Policy — will land via a dedicated CloudFront stack so iteration doesn't roll back the API).
- Automated GDPR Art. 17 deletion (manual today).
- DependaBot config.

---

## Pricing the buyer should know

Steady-state runtime cost for a small-to-mid shop (< 10k orders/month):

- Lambda + API Gateway: pay-per-request, typically **< €5/month**.
- DynamoDB on-demand: **< €5/month** at this volume.
- CloudFront + S3 frontend hosting: **< €2/month**.
- SES outbound mail: €0.10 per 1 000 mails.
- PayPal: standard PayPal fees, no add-on from this platform.

No reserved capacity, no per-seat licensing, no minimum spend.
