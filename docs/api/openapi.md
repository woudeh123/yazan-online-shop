# OpenAPI Spec + Swagger Portal

The full machine-readable API contract for Yazan Shop.

## Where it lives

| Environment | Portal                                 | Spec (JSON)                              |
| ----------- | -------------------------------------- | ---------------------------------------- |
| **prod**    | `https://swagger.<domain>`             | `https://swagger.<domain>/openapi.json`  |
| **dev**     | `https://swagger-dev.<domain>`         | `https://swagger-dev.<domain>/openapi.json` |
| **local**   | Open `docs-portal/public/index.html` after running the generator. | `docs-portal/dist/openapi.json` |

Each environment serves its own static bucket (`yazan-shop-docs-${env}-${accountId}`) fronted by a dedicated CloudFront distribution (`DocsPortalDistribution` in [backend/template.yaml](../../backend/template.yaml)). The portal HTML lives in [docs-portal/public/index.html](../../docs-portal/public/index.html).

## How the spec is built

```mermaid
flowchart LR
  TPL[backend/template.yaml] --> GEN[generate_openapi.py]
  HND[backend/src/lambdas/**] --> GEN
  META[backend/scripts/operation_metadata.py] --> GEN
  BASE[docs-portal/openapi-base.yaml] --> GEN
  GEN --> JSON[docs-portal/dist/openapi.json]
  GEN --> YAML[docs-portal/dist/openapi.yaml]
  JSON --> S3[(S3 DocsPortalBucket)]
  YAML --> S3
  S3 --> CF[CloudFront DocsPortalDistribution]
  CF --> USER[swagger.<domain>]
```

1. **Discovery**: [`generate_openapi.py`](../../backend/scripts/generate_openapi.py) walks `template.yaml`, finds every `AWS::Serverless::Function` whose `Events.*.Type == HttpApi`, pulls `(method, path)` from the event props.
2. **Inspection**: for each handler it reads the source file via `ast` to grab the module docstring and to detect `is_admin(event)` / `get_user_id(event)` usage. Those drive the default `security`, `403`, and `401` responses.
3. **Overlay**: per-operation request/response schemas come from [`operation_metadata.py`](../../backend/scripts/operation_metadata.py) — a flat dict keyed by `(METHOD, PATH)`. Missing entries produce a stub + a CI warning.
4. **Base merge**: [`docs-portal/openapi-base.yaml`](../../docs-portal/openapi-base.yaml) supplies `info`, `servers`, `tags`, `components.schemas`, `components.securitySchemes`, and shared `responses`.
5. **Validation**: `openapi-spec-validator` runs against the 3.1.0 schema. CI fails on errors.
6. **Deploy**: CI uploads `index.html`, `openapi.json`, `openapi.yaml` to the docs S3 bucket and invalidates the CloudFront distribution.

## Adding / changing an endpoint

The auto-discovery covers paths, methods, tags, and auth. You need to update one place for the request/response shape:

1. Add or edit the route in [`backend/template.yaml`](../../backend/template.yaml).
2. Add the matching `(METHOD, PATH)` entry in [`operation_metadata.py`](../../backend/scripts/operation_metadata.py) with `summary`, `requestBody`, `responses`. **Without this entry CI prints a warning and the portal shows a stub.**
3. Push. CI regenerates the spec and updates the portal on every PR (dev) / merge to main (prod).

## Cross-cutting docs

| Topic                | Where                                                            |
| -------------------- | ---------------------------------------------------------------- |
| Auth (Cognito → JWT) | [authentication.md](./authentication.md)                          |
| Order flow           | [`../features/FLOWS.md`](../features/FLOWS.md)                    |
| Workflow workers     | [`../architecture/workflows.md`](../architecture/workflows.md)    |
| Webhooks             | [webhooks.md](./webhooks.md)                                       |
| Internal events      | [internal-events.md](./internal-events.md)                         |
| Per-group endpoints  | [orders.md](./orders.md), [payments.md](./payments.md), [products.md](./products.md), [admin.md](./admin.md), [users.md](./users.md) |

## Tags (= top-level groups in Swagger UI)

| Tag         | Lambdas group(s)                              |
| ----------- | --------------------------------------------- |
| Products    | `lambdas/products/`                           |
| Orders      | `lambdas/orders/`                             |
| Payments    | `lambdas/paypal/` (excl. webhook)             |
| Coupons     | `lambdas/coupons/`                            |
| Reviews     | `lambdas/reviews/`                            |
| Wishlist    | `lambdas/wishlist/`                           |
| Newsletter  | `lambdas/newsletter/`                         |
| Account     | `lambdas/gdpr/`                               |
| Public      | `lambdas/public/`                             |
| Admin       | any path under `/admin/*` (cross-group)       |
| Webhooks    | PayPal webhook (`lambdas/paypal/paypal_webhook.py`) |

`workflow/*` workers (`validate_payment`, `create_order_record`, `update_inventory`, `send_confirmation`) have **no HTTP routes** and therefore do not appear in the OpenAPI spec. See [internal-events.md](./internal-events.md).

## Security

- The portal is **read-only static** content. There are no editable forms beyond Swagger UI's "Try it out".
- The portal accepts a Cognito **ID token** in a sticky input. It's stored in `sessionStorage` (never `localStorage`) and sent as `Authorization: Bearer <token>` on every request.
- The portal is **not** behind Cognito itself; the spec contains no secrets (parameter `NoEcho: true` on every PayPal credential keeps them out of stack outputs, which is the only thing we publish).
- If you ever need to hide it from the public internet: add a CloudFront viewer-request function that 403s without a basic-auth header, or front the distribution with Cognito-authenticated CloudFront via Lambda@Edge.

## Local preview

```bash
cd backend
pip install pyyaml openapi-spec-validator
python scripts/generate_openapi.py        # writes docs-portal/dist/
cd ..
python -m http.server -d docs-portal 8000
# Browse http://localhost:8000/public/ — copy dist/openapi.json next to public/ if needed
```

The generator exits non-zero on validation failure, so it can be wired into a pre-commit hook.

## Caveats

- **The spec is generated, not authoritative**. The authoritative path/method list is `template.yaml`. The hand-curated schemas are authoritative for request/response shapes — keep them in sync with the code.
- **`workflow/*` workers** are intentionally excluded from the spec. They are Step Functions tasks, not API consumers.
- **Cognito refresh / sign-in / signup** are not documented as endpoints because they don't go through our API Gateway — the SPA talks to Cognito directly via the JS SDK. See [authentication.md](./authentication.md).
