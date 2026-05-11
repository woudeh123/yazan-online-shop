# Environment Variable Strategy

## Where vars come from

**Backend Lambdas** receive env vars from three sources, in order:

1. **`Globals.Function.Environment.Variables`** in `template.yaml` — applied to every Lambda. Today these are:
   - `ENVIRONMENT` (`dev` / `prod`)
   - `PRODUCTS_TABLE`, `ORDERS_TABLE`, `ORDER_FEEDBACK_TABLE`, `SHOP_REVIEWS_TABLE`, `WISHLIST_TABLE`, `COUPONS_TABLE`, `NEWSLETTER_TABLE`, `AUDIT_TABLE`, `AD_SPEND_TABLE`, `GOALS_TABLE`
   - `PRODUCT_IMAGES_BUCKET`
   - `FRONTEND_DOMAIN`
2. **Per-function `Environment.Variables`** for variables not relevant to every function:
   - `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, `PAYPAL_MODE` — only on `paypal_*` Lambdas, `validate_payment`, `refund_order`.
   - `SES_EMAIL_FROM`, `SELLER_EMAIL` — only on mail-sending Lambdas.
   - `ORDER_WORKFLOW_ARN` — on `create_order` and `paypal_capture`.
3. **CloudFormation parameters** (`samconfig.toml` / GitHub Actions) supply the actual values; SAM substitutes them into the Lambda env at deploy time.

**Frontend** reads from `frontend/src/environments/environment{,.dev,.prod}.ts` at build time. Values are:

```ts
{
  production: boolean,
  apiUrl: string,
  cognitoUserPoolId: string,
  cognitoClientId: string,
  cognitoRegion: string,
  paypalClientId: string,
}
```

The prod env file is **generated** in CI from CloudFormation outputs + secrets. Don't commit real values.

## Access patterns

### Required vars — fail loud

```python
ORDERS_TABLE = os.environ["ORDERS_TABLE"]
```

If the var is missing, the import fails and the Lambda invocation 500s. That's what we want — config errors should not be silent.

### Optional vars — default + check at use site

```python
AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "")

def log(...):
    if not AUDIT_TABLE:
        return  # audit not configured — skip best-effort
    ...
```

### Don't read env inside the hot path

Read at module top, cache as a constant.

## Adding a new env var

1. Decide whether it belongs in `Globals` (every Lambda needs it) or per-function.
2. Add to `template.yaml`.
3. If the value is sensitive, declare a CloudFormation parameter with `NoEcho: true` and pass via GitHub secret.
4. If it's deploy-environment-specific (sandbox vs live), pass via `PARAMS=()` in the workflow.
5. Update the relevant `os.environ.get(...)` site.
6. Note it in this file.

## Sensitive vars

- `PAYPAL_CLIENT_SECRET` — only on Lambdas that talk to PayPal.
- `PAYPAL_CLIENT_ID` is **not** strictly secret (PayPal's docs accept it on the client), but we still treat it as a CloudFormation `NoEcho` parameter for consistency.
- `SES_EMAIL_FROM`, `SELLER_EMAIL` — semi-public but kept in secrets to avoid public listing.
- No DB passwords (DynamoDB uses IAM, not credentials).

## Frontend env injection in CI

`deploy-prod.yml` regenerates `environment.prod.ts` after the backend deploy:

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

Values come from CloudFormation `Outputs`. Never push real values from a local laptop.

## Local development

Backend:

```bash
cd backend
sam build --template-file template.yaml
sam local start-api --env-vars env.json
```

`env.json` (not committed) supplies the per-function env. Example:

```json
{
  "PayPalCreateOrderFunction": {
    "PAYPAL_CLIENT_ID": "...",
    "PAYPAL_CLIENT_SECRET": "...",
    "PAYPAL_MODE": "sandbox"
  }
}
```

Frontend:

```bash
cd frontend
npm start   # uses environment.ts (apiUrl=http://127.0.0.1:3000)
```

## Stack-level separation

- Dev and prod stacks share an AWS account.
- Physical names are scoped by `${Environment}`, so they cannot collide.
- The shared SES domain identity is **only created by the prod stack** (`HasProdCustomDomain` condition); dev sends through the same prod-verified identity.

## Anti-patterns

- **Don't** hard-code table names or bucket names. Use the env var from `Globals`.
- **Don't** read AWS region from a constant. Use `boto3`'s default region (Lambda sets `AWS_REGION` automatically).
- **Don't** introduce per-environment branches in code (`if ENVIRONMENT == "prod": ...`) except where genuinely needed (the `MOCK-` PayPal shortcut in `validate_payment.py`).
- **Don't** put the same value in three different env vars — pick one canonical name.
