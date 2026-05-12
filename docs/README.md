# Yazan Shop — Engineering Documentation

Persistent engineering knowledge for the OUDEH premium-laptop shop.
**Source of truth** for architecture, flows, conventions, and operations.
Read me before making architectural decisions; update me when you change them.

## Stack at a glance

- **Live API docs** — `https://swagger.<domain>` (prod) / `https://swagger-dev.<domain>` (dev). Auto-generated from `backend/template.yaml` on every deploy. See [api/openapi.md](./api/openapi.md).
- **Frontend** — Angular 17, TypeScript, SCSS, amazon-cognito-identity-js. Hosted on S3 + CloudFront.
- **Backend** — Python 3.13 Lambdas (arm64), AWS SAM, single Lambda Layer for shared code.
- **API** — API Gateway HTTP API with a Cognito JWT authorizer (default-on; public routes opt out).
- **Data** — DynamoDB (10 tables, PAY_PER_REQUEST, DeletionPolicy=Retain).
- **Auth** — Cognito User Pool + `admin` group, USER_SRP_AUTH only, short-lived tokens.
- **Payments** — PayPal REST v2 (server-side create + capture), webhook for async events.
- **Orchestration** — Step Functions Express (order workflow: validate → record → inventory → confirmation).
- **Email** — SES (verified domain identity on prod), HTML + optional PDF invoice.
- **CI/CD** — GitHub Actions with OIDC. PR → dev stack, merge to `main` → prod stack.

## Documentation map

```
docs/
├── README.md                    ← you are here
├── architecture/                ← how the system is built
│   ├── frontend.md
│   ├── backend.md
│   ├── infrastructure.md
│   ├── authentication.md
│   ├── deployment.md
│   ├── data-flow.md
│   ├── event-flow.md
│   ├── workflows.md
│   └── security.md
├── features/                    ← what the system does
│   ├── FEATURES.md
│   ├── FLOWS.md
│   ├── FEATURE_MATRIX.md
│   └── CRITICAL_SYSTEMS.md
├── api/                         ← endpoint reference
│   ├── authentication.md
│   ├── orders.md
│   ├── payments.md
│   ├── products.md
│   ├── users.md
│   ├── admin.md
│   ├── referrals.md
│   └── tickets.md
├── decisions/                   ← why
│   ├── serverless.md
│   ├── dynamodb.md
│   ├── step-functions.md
│   ├── cognito.md
│   ├── cloudfront-s3.md
│   ├── paypal.md
│   └── architecture-tradeoffs.md
├── technical-debt/              ← what's risky
│   ├── risks.md
│   ├── bottlenecks.md
│   ├── coupling.md
│   ├── missing-tests.md
│   ├── scalability.md
│   ├── observability.md
│   └── cost-optimization.md
├── conventions/                 ← how we write code
│   ├── naming.md
│   ├── backend.md
│   ├── frontend.md
│   ├── lambdas.md
│   ├── environments.md
│   ├── testing.md
│   ├── error-handling.md
│   └── deployment.md
└── operations/                  ← run-book
    ├── deployment-checklist.md
    ├── rollback.md
    ├── backup-recovery.md
    ├── incident-response.md
    ├── monitoring.md
    └── production-checks.md
```

## High-level diagram

```mermaid
flowchart LR
  U[User Browser]
  CF[CloudFront + S3<br/>Angular SPA]
  AG[API Gateway HTTP API<br/>+ Cognito JWT Authorizer]
  L[Lambda Functions<br/>Python 3.13 arm64]
  SF[Step Functions Express<br/>Order Workflow]
  D[(DynamoDB<br/>10 tables)]
  P[PayPal REST v2]
  SES[Amazon SES]
  CG[Cognito User Pool]

  U -->|HTTPS| CF
  U -->|JWT ID token| AG
  CF -.serves SPA.-> U
  AG --> L
  L --> D
  L --> SF
  SF --> L
  L --> P
  P -->|webhook| AG
  L --> SES
  U <--> CG
  L -.reads JWT claims.-> AG
```

## Conventions you should know before touching code

- Reference [conventions/lambdas.md](./conventions/lambdas.md) before adding a Lambda.
- All DynamoDB access goes through `shared.dynamodb.*` helpers (no inline `boto3.resource` in Lambdas — except a few legacy workflow workers).
- Response shape is always `{statusCode, headers, body}` built via `shared.response.success/error`.
- Auth + group checks live in `shared.auth` — never re-parse JWTs in handlers.
- HTML in mails always escapes user-supplied values via `shared.mail.esc()`.

## Where things live (quick map)

| Concern             | Path                                                          |
| ------------------- | ------------------------------------------------------------- |
| Infra (SAM)         | `backend/template.yaml`                                       |
| Lambda handlers     | `backend/src/lambdas/<group>/<name>.py`                       |
| Shared Python code  | `backend/layers/shared/python/shared/`                        |
| Tests               | `backend/tests/unit/`, `backend/tests/integration/`           |
| Angular services    | `frontend/src/app/core/services/`                             |
| Angular features    | `frontend/src/app/features/<feature>/`                        |
| Environments        | `frontend/src/environments/environment{,.dev,.prod}.ts`       |
| CI                  | `.github/workflows/deploy-{dev,prod,iam,cert}.yml`            |

## How to read the rest of this folder

1. New to the project → start with [architecture/infrastructure.md](./architecture/infrastructure.md) and [architecture/data-flow.md](./architecture/data-flow.md).
2. Adding a new endpoint → read [conventions/lambdas.md](./conventions/lambdas.md) then look at [api/](./api) for the closest existing pattern.
3. Touching the checkout → read [features/FLOWS.md](./features/FLOWS.md) (paypal flow) and [architecture/workflows.md](./architecture/workflows.md).
4. Deploying → [operations/deployment-checklist.md](./operations/deployment-checklist.md).
5. Production fire → [operations/incident-response.md](./operations/incident-response.md).
