# Lambda Conventions

Read [backend.md](./backend.md) first. This file is the rubric for **adding** a Lambda.

## Checklist for a new Lambda

1. **Pick a group**. New code goes under `backend/src/lambdas/<group>/<verb>_<noun>.py`. Don't create a new group unless the function doesn't fit any existing one.
2. **Write the docstring**. One-line purpose + any non-obvious invariant.
3. **Follow the handler template** (in [backend.md](./backend.md#module-layout)).
4. **Add the function resource to `template.yaml`**:
   - Place it in the matching `# ============ … ============` section.
   - `FunctionName: !Sub 'yazan-shop-<verb>-<noun>-${Environment}'`.
   - `Handler: <file>.handler`.
   - `CodeUri: src/lambdas/<group>/`.
   - **Smallest** SAM-managed policy (`DynamoDBReadPolicy` over `DynamoDBCrudPolicy` when possible).
   - Add the API event with the right path / method / authorizer.
5. **Add tests** under `backend/tests/unit/test_<group>.py`.
6. **Update the OpenAPI metadata** — add a `(METHOD, PATH)` entry in [`backend/scripts/operation_metadata.py`](../../backend/scripts/operation_metadata.py) with `summary`, `requestBody`, `responses`. Without it the Swagger portal shows a stub and CI warns. See [api/openapi.md](../api/openapi.md).
7. **Update the prose docs** — `docs/api/<group>.md` and `docs/features/FEATURES.md`.

## When to make a new Lambda vs. extend an existing one

- **New Lambda** if it touches a distinct DynamoDB table set, has a different IAM profile, or has a different timeout / memory need.
- **Multi-route Lambda** is OK for low-volume admin endpoints that share permissions and dispatch logic. Examples: `admin_coupons.py`, `admin_insights.py`. The handler dispatches on `event.routeKey` or `(method, path)`.
- **Don't** cram unrelated routes into one Lambda just to save lines in the template.

## Multi-route Lambdas

If you need one Lambda to serve multiple routes:

```python
def handler(event, context):
    if not is_admin(event):
        return error("Forbidden", 403)

    method = (event.get("requestContext", {})
                   .get("http", {})
                   .get("method", "GET")).upper()
    route_key = event.get("routeKey", "")  # e.g. "POST /admin/coupons"

    if method == "GET" and route_key.endswith("/admin/coupons"):
        return _list(...)
    if method == "POST" and route_key.endswith("/admin/coupons"):
        return _create(...)
    if method == "DELETE" and "/admin/coupons/" in route_key:
        return _delete(...)
    return error(f"Method {method} not supported", 405)
```

The SAM `Events` block on the function lists every (path, method) pair separately. See `AdminCouponsFunction` and `AdminInsightsFunction` in `template.yaml`.

## Memory / timeout

- Default (from `Globals.Function`): 256 MB, 15 s timeout.
- Override only when needed:
  - **512 MB**: PDF generation (`UpdateOrderStatusFunction`).
  - **30 s timeout**: heavy scans (`SalesDashboardFunction`, `ExportOrdersCsvFunction`, `ExportMyDataFunction`), refund flow (`RefundOrderFunction`).
- arm64 everywhere.

## IAM

- **Always** use SAM-managed policies (`DynamoDBReadPolicy`, `DynamoDBCrudPolicy`, `S3ReadPolicy`, `S3WritePolicy`, `S3CrudPolicy`, `StepFunctionsExecutionPolicy`).
- For SES, inline:
  ```yaml
  - Version: '2012-10-17'
    Statement:
      - Effect: Allow
        Action: [ses:SendEmail, ses:SendRawEmail]
        Resource: '*'
  ```
- Never grant `*:*`. If you need a wildcard action, scope the Resource.
- A Lambda that only **reads** a table should have `DynamoDBReadPolicy`, not `DynamoDBCrudPolicy`.

## Environment variables

- Table names come from `Globals.Function.Environment.Variables` automatically. You don't need to re-list them per function.
- Function-specific vars (PayPal credentials, SES sender, workflow ARN) go on the per-function `Environment.Variables` block.

## API event configuration

```yaml
Events:
  Api:
    Type: HttpApi
    Properties:
      ApiId: !Ref ShopApi
      Path: /something
      Method: POST
      # Auth.Authorizer omitted = use the default Cognito authorizer
      # For public endpoints, opt out explicitly:
      Auth:
        Authorizer: NONE
```

## Logging in handlers

- `print(f"context: {detail}")` is fine.
- Include user/order/resource identifiers in error logs so CloudWatch search is useful.
- Don't log full request bodies — they may contain PII.

## Step Functions workers

If you're adding a worker:

- Place under `backend/src/lambdas/workflow/`.
- Receive `event` whose payload may be wrapped (`event.get("Payload", event)`).
- Return a JSON-serializable dict that's safe for `parse_float=Decimal` round-tripping downstream.
- Add to the state machine `DefinitionString` and the role's policy.

## Don'ts

- **Don't** create a Lambda just to wrap a single DynamoDB call without auth/validation. (We don't have any of these today — keep it that way.)
- **Don't** import `requests` for AWS calls — use `boto3`.
- **Don't** re-implement helpers that exist in `shared/`.
- **Don't** instantiate `boto3.resource("dynamodb")` per call — use `shared.dynamodb.get_dynamodb()` or a module-level singleton.
- **Don't** mutate environment variables at runtime.
