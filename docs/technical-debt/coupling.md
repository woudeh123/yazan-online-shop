# Coupling & Missing Abstractions

Places where two parts of the system are knit too tightly, and the cheapest cuts.

## Duplicated logic

### Workflow input construction

- **Where**: `lambdas/orders/create_order.py` and `lambdas/paypal/paypal_capture.py` both build a `workflow_input` dict with the same shape.
- **Why bad**: schema drift between the two entry points. Adding `couponMeta` in one place but not the other broke once already.
- **Fix**: lift into `shared/orders.py:build_workflow_input(...)`.

### PayPal access-token + base-URL

- **Where**: `_get_paypal_base_url` + `_get_paypal_access_token` are duplicated **verbatim** in `paypal_create.py`, `paypal_capture.py`, `paypal_webhook.py`, `validate_payment.py`, and (slightly differently) `refund_order.py`.
- **Why bad**: same function in 5 places; bug fixes have to land 5 times.
- **Fix**: `shared/paypal.py` with `client()` returning an authenticated `requests.Session` with caching.

### Decimal JSON encoder

- **Where**: every Lambda that returns DynamoDB items has a `DecimalEncoder` class.
- **Fix**: move it once into `shared/response.py` and re-export.

### Stock check in `create_order` vs `paypal_create`

- **Where**: `create_order.py:80–106` and `paypal_create.py:90–117` do nearly the same loop (get product, check stock, sum subtotal).
- **Fix**: `shared/orders.py:line_items_from_cart(items)` returning `(order_items, paypal_items, subtotal)` or raising `ValidationError`.

### Customer field validation

- **Where**: `create_order.py:68–78` and `paypal_create.py:79–88` build the same `customer_clean` dict via the same `require_*` calls.
- **Fix**: `shared/validation.validate_customer(raw)`.

## Tight coupling

### Step Functions definition couples to four worker Lambda names

- **Where**: `OrderWorkflowStateMachine.DefinitionString` inlines `${ValidatePaymentFunction.Arn}` etc.
- **Why annoying**: renaming a worker function means editing the inline JSON.
- **Tolerable**: same template anyway. Just be aware.

### `paypal_capture` triggers the workflow asynchronously, returns before it's done

- **Where**: `paypal_capture.py:130–153` starts the SF execution but does not wait.
- **Risk**: customer sees "danke" page; meanwhile `UpdateInventory` fails. They get an email later. UX gap.
- **Fix**: poll order status from the frontend; or use `StartSyncExecution` like `create_order` does.

### Admin component is a god component

- **Where**: `frontend/src/app/features/admin/admin.component.{ts,html,scss}`.
- **Bad effect**: tests don't exist, partial refactors are scary, design system changes ripple everywhere.

### `update_order_status` does everything

- **Where**: `lambdas/admin/update_order_status.py`.
- **Does**: validate input, lookup order via GSI, update DynamoDB, append statusHistory, audit, build PDF, send mail (with or without PDF), choose subject line.
- **Why annoying**: every change risks touching the mail layer.
- **Fix**: extract `_apply_status_update(order, status, ...)` and `_notify_customer(order, status, ...)` and test each.

## Missing abstractions

### No "order" model class

- Orders are passed around as raw `dict`s. Field names drift (`paymentStatus` vs `orderStatus` confusion).
- **Fix**: `shared/types.py:Order` dataclass or Pydantic model. Validate at the boundary; pass typed objects through.

### No central error → response mapping

- Each Lambda catches its own exceptions and returns `error("...", 5xx)`. Some catch `ValidationError`, some don't.
- **Fix**: `@shared.handler` decorator that catches `ValidationError → 400`, `UnauthorizedError → 401`, `NotFoundError → 404`, anything else → 500 with logging.

### Mail templates are inline HTML strings

- **Where**: `shared/mail.py`.
- **Why annoying**: hard to preview, no syntax highlighting, easy to break HTML by escaping wrong.
- **Fix when**: emails get rich enough to need separate `.html` files + a Jinja2 renderer.

### No DI / no test seams

- `boto3.client` is module-level. Tests use `moto` to patch the whole AWS surface, which works but is heavy.
- **Fix**: inject the boto resource (default = `get_dynamodb()`) so tests can pass a fake.

## Healthy decoupling (don't undo this)

- **`shared.coupons`** as the single source of truth for discount math — checkout preview, PayPal create, and order create all call it. **Keep it that way.**
- **`shared.audit`** as the single audit-write helper — keeps the format consistent and swallows errors centrally.
- **`shared.validation`** raising one error class (`ValidationError`) means every handler catches it the same way.
- **API GW JWT authorizer** does the authentication once at the edge — Lambdas never re-parse tokens.
