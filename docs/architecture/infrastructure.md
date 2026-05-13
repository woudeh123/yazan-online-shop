# AWS Infrastructure

All resources are managed by one SAM template: `backend/template.yaml`. Two ancillary templates exist:

- `backend/template-iam.yaml` — one-time bootstrap of the GitHub OIDC role.
- `backend/template-cert.yaml` — ACM certificate stack (must be deployed in `us-east-1` for CloudFront).

Region: **eu-central-1** for everything except the CloudFront certificate.

## Resource inventory

```mermaid
flowchart TB
  subgraph Auth
    UP[Cognito UserPool<br/>yazan-shop-${env}]
    UPC[UserPoolClient<br/>web]
    AG[Admin Group]
  end

  subgraph Edge
    CF[CloudFront Distribution]
    OAC[Origin Access Control]
    FB[(S3 FrontendBucket<br/>private)]
    R53A[Route53 A/AAAA<br/>shop.* / dev.shop.*]
  end

  subgraph API
    HTTP[API Gateway HTTP API<br/>+ JWT Authorizer]
  end

  subgraph Compute
    L[~30 Lambda Functions]
    SL[Shared Layer]
    SM[Step Functions Express<br/>OrderWorkflow]
  end

  subgraph Data
    T1[(Products)]
    T2[(Orders + GSI orderId)]
    T3[(OrderFeedback)]
    T4[(ShopReviews)]
    T5[(Coupons)]
    T6[(Newsletter)]
    T7[(Wishlist)]
    T8[(AuditLog)]
    T9[(AdSpend)]
    T10[(Goals)]
    IB[(S3 ProductImagesBucket<br/>public-read)]
  end

  subgraph Mail
    SES[SES Identity + DKIM]
  end

  CF --> FB
  CF -. OAC sigv4 .-> FB
  R53A --> CF
  HTTP --> L
  L --> SL
  L --> SM
  SM --> L
  L --> T1 & T2 & T3 & T4 & T5 & T6 & T7 & T8 & T9 & T10
  L --> IB
  L --> SES
  UP --> HTTP
```

## Lambda

- Runtime: **python3.13**, **arm64**, 256 MB default (512 MB for the PDF-emitting `UpdateOrderStatusFunction`, 30 s timeout on `RefundOrderFunction` / `ExportOrdersCsvFunction` / `SalesDashboardFunction` / `ExportMyDataFunction`).
- Globals (`template.yaml` → `Globals.Function`):
  - Default Timeout: 15 s.
  - Env vars injected on every function: `ENVIRONMENT`, every table name (`PRODUCTS_TABLE`, …), `PRODUCT_IMAGES_BUCKET`, `FRONTEND_DOMAIN`.
  - Shared Layer attached to every function.

## API Gateway

- Type: **HTTP API** (`AWS::Serverless::HttpApi`), not REST API — faster cold start, lower price.
- Stage name = environment (`dev` / `prod`).
- Default authorizer: Cognito JWT (issuer = pool URL, audience = web client ID). Public endpoints opt out per-route.
- Throttle: 25 req/s steady, 50 burst on the default stage settings — narrow enough to slow scrapers / brute force without affecting checkout traffic.

## Step Functions

- Single state machine: **OrderWorkflow** (`AWS::StepFunctions::StateMachine`).
- Type: **EXPRESS** — high-throughput, sub-second, 5-min max execution. Logs to `OrderWorkflowLogGroup` (retention 14 days, ALL events incl. data).
- IAM role: `OrderWorkflowRole`, allowed to invoke only the four worker Lambdas explicitly. No `lambda:*` wildcard.

See [workflows.md](./workflows.md) for the state diagram.

## DynamoDB tables

All tables: **PAY_PER_REQUEST**, `DeletionPolicy: Retain`, `UpdateReplacePolicy: Retain`, **PITR enabled** (35-day point-in-time restore). Prod tables are also covered by a weekly AWS Backup plan with 90-day retention, deployed as a **separate stack** (`backend/template-backup.yaml` → `yazan-shop-backup-prod`) to keep backup-config failures from rolling back app deploys. Restore procedure: [operations/backup-recovery.md](../operations/backup-recovery.md). Detailed key design and access patterns are in [data-flow.md](./data-flow.md).

| Logical name        | Physical name pattern                   | Keys                          | Indexes                |
| ------------------- | --------------------------------------- | ----------------------------- | ---------------------- |
| ProductsTable       | `yazan-shop-products-${env}`            | `id` (S)                      | —                      |
| OrdersTable         | `yazan-shop-orders-${env}`              | `userId` (HASH), `orderId` (RANGE) | GSI `orderId-index` (HASH=orderId, ProjectionType=ALL) |
| OrderFeedbackTable  | `yazan-shop-order-feedback-${env}`      | `orderId` (HASH), `userId` (RANGE) | — |
| ShopReviewsTable    | `yazan-shop-reviews-${env}`             | `userId` (HASH)               | —                      |
| CouponsTable        | `yazan-shop-coupons-${env}`             | `code` (HASH)                 | —                      |
| NewsletterTable     | `yazan-shop-newsletter-${env}`          | `email` (HASH)                | —                      |
| AuditLogTable       | `yazan-shop-audit-${env}`               | `logId` (HASH, UUID)          | —                      |
| WishlistTable       | `yazan-shop-wishlist-${env}`            | `userId` (HASH), `productId` (RANGE) | —             |
| AdSpendTable        | `yazan-shop-ad-spend-${env}`            | `date` (HASH), `channel` (RANGE) | —                  |
| GoalsTable          | `yazan-shop-goals-${env}`               | `month` (HASH, "YYYY-MM")     | —                      |
| TodosTable          | `yazan-shop-todos-${env}`               | `userId` (HASH), `itemId` (RANGE) | —                  |
| TicketsTable        | `yazan-shop-tickets-${env}`             | `userId` (HASH), `ticketId` (RANGE) | GSI `ticketId-index` (HASH=ticketId, ProjectionType=ALL) |

## S3

Two buckets:

1. **FrontendBucket** — `yazan-shop-frontend-${env}-${accountId}`. Fully private, only readable through CloudFront OAC.
2. **ProductImagesBucket** — `yazan-shop-images-${env}-${accountId}`. Public-read (bucket policy `s3:GetObject` for `*`), with tight CORS limited to the frontend origin + localhost for `PUT` (used by `generate_upload_url` presigned URL flow).

## CloudFront

- `CachingOptimized` managed cache policy (`658327ea-…`).
- HTTP/2 + HTTP/3.
- PriceClass_100 (cheapest tier — North America + Europe).
- 403/404 → `/index.html` 200 (SPA fallback).
- Aliases: `shop.<domain>` (prod) or `dev.shop.<domain>` (dev), conditional on `DomainName` parameter.
- Viewer cert: ACM cert from the us-east-1 cert stack.

## Cognito

- **UserPool** with email-based usernames, password policy ≥ 8 chars (lower, upper, digit; symbols not required).
- **AdminGroup** — single privileged group. Admin status = group membership; no per-feature roles.
- **UserPoolClient** — no client secret, `ALLOW_USER_SRP_AUTH` + `ALLOW_REFRESH_TOKEN_AUTH` only.
  - Access token TTL: 1 hour.
  - ID token TTL: 1 hour.
  - Refresh token TTL: **1 day**. Closing the browser for a day forces re-login.
- `PreventUserExistenceErrors: ENABLED` (Cognito returns the same error for unknown user / wrong password).

## SES (custom domain only on prod)

The whole SES setup is gated on `HasProdCustomDomain` (so dev can co-exist without conflicting on shared identities).

- `EmailIdentity` for the apex domain.
- `EmailIdentity` for `shop.<domain>` with custom MAIL FROM `mail.shop.<domain>`.
- DKIM CNAME records (3 each), SPF TXT, MX record, DMARC TXT.

## IAM model

- Each Lambda gets the **narrowest** SAM-managed policy possible: `DynamoDBReadPolicy` / `DynamoDBCrudPolicy` / `S3ReadPolicy` / `S3WritePolicy` / `S3CrudPolicy` / `StepFunctionsExecutionPolicy`.
- SES permissions are inlined per-Lambda (`ses:SendEmail`, `ses:SendRawEmail`) on the few functions that mail.
- Step Functions role can invoke only the four named worker Lambdas — no wildcards.
- Deploys use **GitHub OIDC** (no long-lived AWS keys). Role ARNs stored in repo Variables, not Secrets.

## Custom domains (optional)

If `DomainName`, `HostedZoneId`, and `CloudFrontCertArn` are all provided:
- CloudFront gets `shop.<domain>` (prod) or `dev.shop.<domain>` (dev) as alias.
- Route 53 A + AAAA records added.
- (API custom domain is currently disabled — clients hit `https://${ShopApi}.execute-api.eu-central-1.amazonaws.com/${env}` directly.)

## What is **not** provisioned

- No NAT, no VPC. Lambdas run in the AWS-managed VPC (default).
- No WAF (yet — see [technical-debt/risks.md](../technical-debt/risks.md)).
- No EventBridge, SQS, SNS.
- No DynamoDB streams.
- No ElastiCache / Redis.
- No CloudWatch alarms or dashboards (see [operations/monitoring.md](../operations/monitoring.md)).
