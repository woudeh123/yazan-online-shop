# Deployment Architecture

Two environments, one CloudFormation stack each, deployed by GitHub Actions using OIDC (no long-lived AWS keys).

## Environments

| Environment | Stack             | Frontend host                                     | PayPal   | API URL                                                       |
| ----------- | ----------------- | ------------------------------------------------- | -------- | ------------------------------------------------------------- |
| local       | n/a (`sam local`) | `ng serve` (4200)                                 | sandbox  | http://127.0.0.1:3000                                         |
| dev         | yazan-shop-dev    | CloudFront — `dev.shop.<domain>` (if configured)  | sandbox  | `https://<api>.execute-api.eu-central-1.amazonaws.com/dev`    |
| prod        | yazan-shop-prod   | CloudFront — `shop.<domain>` (if configured)      | live     | `https://<api>.execute-api.eu-central-1.amazonaws.com/prod`   |

Both stacks share the same AWS account; resource names are scoped by `${Environment}` so they coexist without collision.

## Pipelines

`.github/workflows/`:

- **deploy-iam.yml** — one-time bootstrap. Creates the GitHub OIDC IAM role from `backend/template-iam.yaml`. Outputs the role ARN; store as repository variable `AWS_DEPLOY_ROLE_ARN_PROD` / `AWS_DEPLOY_ROLE_ARN_DEV`.
- **deploy-cert.yml** — manual. Deploys an ACM certificate stack to **us-east-1** (CloudFront requirement). Output cert ARN is read by `deploy-{dev,prod}.yml` via `aws cloudformation describe-stacks`.
- **deploy-dev.yml** — on every PR. Deploys backend, injects env, builds Angular, syncs to S3, invalidates CloudFront. Same shape as prod minus tests.
- **deploy-prod.yml** — on merge to `main`. Runs **pytest** first, then the same backend → frontend → invalidate sequence with the prod parameters and PayPal **live** mode.

```mermaid
flowchart LR
  PR[PR opened] -->|deploy-dev.yml| DEV
  MAIN[merge to main] -->|deploy-prod.yml| TESTS
  TESTS[pytest tests/ -v] --> PROD
  DEV[dev stack] --> CF1[CloudFront invalidate]
  PROD[prod stack] --> CF2[CloudFront invalidate]
```

## CloudFormation parameter sourcing

| Parameter             | Source                                                             |
| --------------------- | ------------------------------------------------------------------ |
| `Environment`         | hard-coded in the workflow (`dev` / `prod`)                        |
| `PayPalClientId`      | GitHub secret `PAYPAL_CLIENT_ID_DEV` / `PAYPAL_CLIENT_ID_PROD`     |
| `PayPalClientSecret`  | GitHub secret `PAYPAL_CLIENT_SECRET_DEV` / `PAYPAL_CLIENT_SECRET_PROD` |
| `PayPalMode`          | `sandbox` (dev) / `live` (prod)                                    |
| `FrontendDomain`      | computed: `https://shop.<DOMAIN_NAME>` if custom domain, else `https://${FRONTEND_DOMAIN_PROD}` secret |
| `SESEmailFrom`        | GitHub secret `SES_EMAIL_FROM`                                     |
| `SellerEmail`         | GitHub secret `SELLER_EMAIL` (fallback to SES_EMAIL_FROM)          |
| `DomainName`          | GitHub variable `DOMAIN_NAME` (optional)                           |
| `HostedZoneId`        | GitHub variable `HOSTED_ZONE_ID` (optional)                        |
| `CloudFrontCertArn`   | read from us-east-1 cert stack output `CertificateArn`             |

## Frontend env injection

`environment.prod.ts` is generated at build time inside the workflow:

```bash
cat > frontend/src/environments/environment.prod.ts << 'EOF'
export const environment = {
  production: true,
  apiUrl: 'INJECT_API_URL',
  cognitoUserPoolId: 'INJECT_USER_POOL_ID',
  cognitoClientId: 'INJECT_CLIENT_ID',
  cognitoRegion: 'INJECT_REGION',
  paypalClientId: 'INJECT_PAYPAL_CLIENT_ID'
};
EOF
sed -i "s|INJECT_API_URL|${API_URL}|g" ...
```

Values come from CloudFormation outputs (`describe-stacks`) + the PayPal client ID secret. Do not commit real values.

## S3 deployment

```bash
aws s3 sync frontend/dist/yazan-shop/ s3://${frontend_bucket}/ \
  --delete \
  --cache-control "public, max-age=31536000, immutable" \
  --exclude "index.html"
aws s3 cp frontend/dist/yazan-shop/index.html s3://${frontend_bucket}/index.html \
  --cache-control "no-cache, no-store, must-revalidate"
```

Hashed assets get a 1-year cache, `index.html` is always re-fetched. CloudFront invalidation (`/*`) follows.

## Deployment risks

- **Single account, single region** — a regional outage takes everything down. No DR plan.
- **`DeletionPolicy: Retain` on every DynamoDB table** — protects data, but means a stack delete leaves orphaned tables that the next deploy will fail on (manual cleanup required).
- **PayPal mode is set at deploy time** — promoting dev → prod requires re-deploying with `PayPalMode=live`. Don't share the same client ID across modes.
- **No blue/green** — `sam deploy` does in-place changeset updates. Lambda code rolls forward atomically per function; CloudFront invalidation is post-deploy.
- **Custom domain coupling** — if `DOMAIN_NAME` is set but the cert isn't ready in us-east-1, the workflow fails loudly (don't silently deploy without the cert).
- **No staging environment** — dev is the only pre-prod gate, and it also runs against PayPal sandbox so live integration bugs may slip through.

## Rollback

See [operations/rollback.md](../operations/rollback.md). Short version: revert the commit, re-merge to main, let `deploy-prod.yml` deploy the previous code.
