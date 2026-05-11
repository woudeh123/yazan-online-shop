# Deployment Conventions

## Pipelines

- **PR → dev** via `.github/workflows/deploy-dev.yml`. No tests. Fast feedback.
- **`main` → prod** via `.github/workflows/deploy-prod.yml`. Runs `pytest` first; deploy gated.
- **One-off cert deploy** via `.github/workflows/deploy-cert.yml` (us-east-1). Run only when issuing a new ACM cert.
- **One-off IAM bootstrap** via `.github/workflows/deploy-iam.yml`. Run once per account to create the OIDC deploy role.

## Branching

- Single long-lived branch: `main`.
- Feature branches off `main`; squash-merge by default.
- **No long-lived feature branches** — merge to `main` weekly at minimum.

## Pull request expectations

- One concern per PR. Don't bundle infrastructure + feature + tests in one mega-PR unless they are genuinely inseparable.
- Title is the eventual commit subject.
- Description: what changed, why, any test coverage notes, deployment risk.
- Squash-merge — the PR title becomes the commit.
- After merge: dev deploys automatically when a PR was opened against this branch; prod deploys on merge to `main`.

## Deploy parameter sourcing

- **GitHub Variables** (visible to admins, not secret): `AWS_DEPLOY_ROLE_ARN_PROD`, `AWS_DEPLOY_ROLE_ARN_DEV`, `DOMAIN_NAME`, `HOSTED_ZONE_ID`.
- **GitHub Secrets** (encrypted): `PAYPAL_CLIENT_ID_PROD/DEV`, `PAYPAL_CLIENT_SECRET_PROD/DEV`, `SES_EMAIL_FROM`, `SELLER_EMAIL`, `FRONTEND_DOMAIN_PROD`.
- **CloudFormation outputs** (read at deploy-time): API URL, Cognito pool/client IDs, frontend bucket name, CloudFront distribution ID, CloudFront cert ARN.

## CloudFront cache strategy

- Hashed assets (`main.<hash>.js`, …) → `public, max-age=31536000, immutable`.
- `index.html` → `no-cache, no-store, must-revalidate`.
- Every deploy invalidates `/*` to be safe.

## Lambda deploys

- `sam deploy` performs a CloudFormation changeset update.
- Lambdas roll forward atomically per function (new function version is published, alias points to it).
- No blue/green; in-place updates only.

## Schema / migration policy

- DynamoDB tables are `DeletionPolicy: Retain` and `UpdateReplacePolicy: Retain` — they survive stack deletes and replacements.
- Adding an attribute is a no-op (nullable on existing rows).
- Removing an attribute means cleaning up consumers first; the data stays in DDB harmlessly.
- Adding a GSI is an in-place operation (no downtime), but the index backfill can take a while.
- **Renaming an attribute** = write the new name + read both + later drop the old. Don't rename in place.

## Feature flags

- We do not use a feature-flag service.
- Two patterns in code:
  - **`ENVIRONMENT`** env var (`MOCK-` payment shortcut in `validate_payment.py` is the only example).
  - **`if not <table-name> set`** patterns for optional features (audit log).
- For UI experiments, gate on `environment.production` or a simple `environment.features.x: boolean` flag.

## Don'ts

- **Don't** deploy from a local laptop. Use the CI workflow.
- **Don't** `--no-confirm-changeset` outside CI — review the changeset in `sam deploy --confirm-changeset` for any manual deploy.
- **Don't** modify the `samconfig.toml` deploy parameters without coordinating — the workflow assumes specific shape.
- **Don't** alter the prod stack without going through `main`. Console drift will be overwritten on the next deploy.
- **Don't** force-push to `main`.
- **Don't** delete a CloudFormation stack with prod data — `Retain` policies will leave orphan resources.

## Emergency procedures

- See [operations/incident-response.md](../operations/incident-response.md).
- Rollback procedure: [operations/rollback.md](../operations/rollback.md).
