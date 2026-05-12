# Pre-Production Deployment Checklist

Run through this when shipping anything that touches checkout, payments, auth, or workflows.

## Before merging the PR

- [ ] **Tests pass locally**: `cd backend && poetry run pytest tests/ -v`.
- [ ] **Lint/typecheck** (if you ran them): no new errors.
- [ ] **No secrets** in the diff (`PAYPAL_CLIENT_SECRET`, `SES_EMAIL_FROM`, real cognito pool IDs).
- [ ] **CLAUDE.md / `docs/`** updated for any architectural shift.
- [ ] **Dev stack still passes the smoke flow** below.

## Dev smoke flow (mandatory before merging payment-touching PRs)

On `dev.shop.<domain>` (or the dev CloudFront URL):

- [ ] Storefront loads. Products list renders.
- [ ] Product detail loads. Related products render.
- [ ] Add to cart, navigate to checkout.
- [ ] **Sign in** with a dev test user. ID token visible in `Authorization` header in Network tab.
- [ ] **PayPal sandbox** flow: render the button, approve a payment, hit `/paypal/capture-order`, see `paymentStatus: completed`.
- [ ] `/orders` shows the new order with `orderStatus: paid`.
- [ ] **Admin** at `/admin` (with admin-group user) shows the order.
- [ ] **Admin status update** to `shipped` with tracking number → customer receives mail (or check SES sandbox quota if mail missing).
- [ ] **Refund** the test order → status flips to `refunded`, mail sent.

## Prod-specific extras

- [ ] **PayPal live mode**: deploy parameter `PayPalMode=live` confirmed (look at the workflow logs).
- [ ] **`SES_EMAIL_FROM` secret** still valid (verified in SES console; not in sandbox).
- [ ] **Cognito user pool** still healthy (recent admin login worked).
- [ ] **CloudFront cert** still valid (not expiring in next 30 days).
- [ ] **DNS records** for `shop.<domain>` resolve to CloudFront.

## After deploy

- [ ] Workflow output ApiUrl matches the SPA's `environment.prod.ts apiUrl`.
- [ ] CloudFront invalidation completed (`/*`).
- [ ] `https://swagger.<domain>` (prod) / `https://swagger-dev.<domain>` (dev) loads; the env pill in the header matches the stack.
- [ ] **Spot-check the spec** — `/openapi.json` has the routes you expect and no `"stub"` warnings (the `deploy-docs` job log lists missing metadata).
- [ ] Place a **€1 live test order** with a real PayPal account; refund immediately.
- [ ] Check the customer + seller confirmation mails arrived.
- [ ] Check the audit log row exists for the refund.

## What to do if any step fails

- Halt the deploy if the smoke flow fails in dev.
- For prod failures: see [rollback.md](./rollback.md). Don't try to fix forward on the prod stack without a tested fix.

## Configuration prerequisites (one-time)

Done already on this account, but verify if re-bootstrapping:

- [ ] GitHub OIDC IAM role exists (deployed via `template-iam.yaml`); ARN stored in repo Variables.
- [ ] ACM cert in `us-east-1` (deployed via `template-cert.yaml`); `yazan-shop-cert` stack exists.
- [ ] Route53 hosted zone for the apex domain exists with `HostedZoneId` stored in repo Variables.
- [ ] PayPal credentials (sandbox + live) stored in repo Secrets.
- [ ] SES domain identity verified.
- [ ] At least one Cognito user added to the `admin` group.
