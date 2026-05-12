# Backend Architecture

Python 3.13 Lambdas on arm64, packaged via AWS SAM. One CloudFormation stack per environment (`yazan-shop-dev`, `yazan-shop-prod`).

## Lambda organization

Handlers live under `backend/src/lambdas/<group>/<name>.py`, where each `<group>` shares a common domain. SAM `CodeUri` points at the group folder so handlers inside the same group share a deployment package.

| Group       | Lambdas                                                                                                              | Auth          |
| ----------- | -------------------------------------------------------------------------------------------------------------------- | ------------- |
| `products`  | `list_products`, `get_product`, `create_product`, `update_product`, `delete_product`, `generate_upload_url`, `related_products` | mixed         |
| `orders`    | `create_order`, `list_orders`, `create_feedback`, `get_feedback`, `update_order_note`                                | user          |
| `paypal`    | `paypal_create`, `paypal_capture`, `paypal_webhook`                                                                  | user + open   |
| `workflow`  | `validate_payment`, `create_order_record`, `update_inventory`, `send_confirmation` (Step Functions workers — no API) | n/a           |
| `admin`     | `seed_products`, `update_order_status`, `list_feedback`, `sales_dashboard`, `admin_insights`, `refund_order`, `export_orders_csv`, `list_audit` | admin |
| `reviews`   | `submit_review`, `list_reviews`, `get_my_review`, `admin_list_reviews`, `delete_review`                              | mixed         |
| `wishlist`  | `add_to_wishlist`, `list_wishlist`, `remove_from_wishlist`                                                           | user          |
| `coupons`   | `validate_coupon`, `admin_coupons`                                                                                   | user + admin  |
| `newsletter`| `subscribe`, `unsubscribe`                                                                                           | open          |
| `gdpr`      | `export_my_data`                                                                                                     | user          |
| `public`    | `recent_sales`                                                                                                       | open          |

Two admin Lambdas multiplex multiple routes by dispatching on `event.routeKey`:
- `admin_coupons.handler` — GET/POST/DELETE `/admin/coupons[/{code}]`
- `admin_insights.handler` — AdSpend CRUD + Goals GET/PUT

This keeps the SAM template lean for low-volume admin writes. Watch the dispatch logic — see [conventions/lambdas.md](../conventions/lambdas.md#multi-route-lambdas).

## Shared layer

`backend/layers/shared/python/shared/` is mounted on every function via the `SharedLayer`. Modules:

| Module          | Purpose                                                                                       |
| --------------- | --------------------------------------------------------------------------------------------- |
| `response.py`   | `success(body, code)` / `error(msg, code)` / `parse_body(event)` — uniform API response shape |
| `auth.py`       | Extracts `sub`, `email`, `name`, groups from JWT claims; `is_admin(event)` group check         |
| `dynamodb.py`   | Cached `boto3.resource` + per-table accessors (`get_products_table()`, …)                     |
| `validation.py` | Strict-typed validators (`require_str`, `require_email`, `require_int`, `require_decimal`, `require_enum`); raises `ValidationError` for 400 mapping |
| `coupons.py`    | `normalize_code`, `fetch_coupon`, `coupon_is_active`, `discount_for`, `increment_usage` — single source of truth for discount math (checkout + paypal_create + create_order all use it) |
| `audit.py`      | `log(actor, action, target, details)` — append-only DynamoDB audit; swallows errors           |
| `mail.py`       | SES `send_html`, `send_html_with_pdf`; per-status email templates (shipped/delivered/returned); `esc()` HTML escaper |
| `invoice.py`    | PDF invoice builder (used by shipping mail attachment)                                        |

**Rule**: Never duplicate logic that already exists in the layer. The shared layer is the canonical place for cross-Lambda behavior.

## Lambda handler pattern

```python
from shared.auth import get_user_id, is_admin
from shared.dynamodb import get_orders_table
from shared.response import error, parse_body, success
from shared.validation import ValidationError, require_str

def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)

    body = parse_body(event)
    if not body:
        return error("Request body is required")

    try:
        name = require_str(body.get("name"), "name", max_len=120)
    except ValidationError as e:
        return error(str(e), 400)

    table = get_orders_table()
    # ... work
    return success({...}, 201)
```

See [conventions/lambdas.md](../conventions/lambdas.md) for the full rubric.

## API Gateway

- Single HTTP API (`ShopApi`) with stage `dev` or `prod` (per environment).
- Default authorizer: `CognitoAuthorizer` (JWT, issuer = the stack's user pool, audience = the web client).
- Public routes opt out via `Auth.Authorizer: NONE`:
  - `GET /products`
  - `GET /products/{id}`
  - `GET /products/{id}/related`
  - `POST /paypal/webhook`
  - `GET /recent-sales`
  - `GET /reviews`
  - `POST /newsletter/subscribe`
  - `GET /newsletter/unsubscribe`
- **Throttling** is set on `DefaultRouteSettings`: 25 req/s steady, 50 burst (per stage).
- **CORS** allow-listed to `FrontendDomain` + `http://localhost:4200` + `http://127.0.0.1:4200`. No wildcard.

## Service boundaries

Even though everything is one stack, logical service boundaries follow the Lambda groups:

- **Catalog** (products/) — read-mostly product data + S3 image upload URLs.
- **Cart** (frontend-only state, no backend).
- **Checkout / Payment** (paypal/ + workflow/ + orders/create_order) — the only path that hits PayPal and Step Functions.
- **Order management** (orders/, admin/update_order_status, admin/refund_order) — admin lifecycle.
- **CRM-lite** (newsletter/, coupons/, reviews/, wishlist/) — engagement features.
- **Admin analytics** (admin/sales_dashboard, admin/admin_insights) — read-heavy aggregation.

## Event-driven patterns

- **Order workflow** — `create_order` and `paypal_capture` both `start_*_execution` on the Order Workflow state machine. See [workflows.md](./workflows.md).
- **PayPal webhook** — async path; updates order on `PAYMENT.CAPTURE.{COMPLETED,DENIED,REFUNDED}`. Idempotent because it sets a status, not increments.
- **Audit log** — every admin mutation calls `shared.audit.log(...)`, which writes to `AuditLogTable` best-effort.
- **No EventBridge / SQS / SNS** is in use today. (Future candidate for the `send_confirmation` retry path.)

## Validation strategy

Two layers of defense:

1. **At Lambda boundary** — `shared.validation` helpers raise `ValidationError`, mapped to HTTP 400 by the handler. Used on every user-facing write endpoint that takes free-form fields.
2. **At DynamoDB writes** — `ConditionExpression` checks for invariants we can't trust the caller for:
   - `create_product`, `admin_coupons._create` — `attribute_not_exists` to prevent overwrite.
   - `update_inventory` — `stock >= qty` so we never go negative.
   - `send_confirmation._claim_send` — `confirmationSent != true` so re-runs don't double-send.

## Error propagation

- Lambda handler catches `ValidationError` → 400.
- Anything else → caught at the bottom of each handler, logged with `print(...)`, returned as `error("...", 500)` (or 502 for downstream PayPal/SES failures).
- Step Function task `Catch` rules route failures to terminal states; see [workflows.md](./workflows.md).
- Audit writes are wrapped in try/except — observability must never block business operations.

## What's deliberately not here

- No FastAPI / Flask / web framework. Each Lambda is a bare `handler(event, context)`.
- No ORM. `boto3.resource("dynamodb").Table(...)` directly.
- No DI container. Module-level singletons (e.g. `_dynamodb` cache in `shared.dynamodb`).
- No async / aiohttp. Everything is sync `requests` (PayPal) + sync `boto3`.

These choices are intentional — see [decisions/serverless.md](../decisions/serverless.md).
