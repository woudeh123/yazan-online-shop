# Error Handling Conventions

## Three classes of error

### 1. Validation (client's fault)

- Triggered by `shared.validation.require_*` raising `ValidationError`.
- Caught in the handler, converted to **400** with the error message.
- Customer-facing messages should be **German** when surfaced in the UI (`"Code nicht gefunden."`, `"'<name>' ist nicht mehr verfügbar"`).

```python
try:
    name = require_str(body.get("name"), "name", max_len=120)
except ValidationError as e:
    return error(str(e), 400)
```

### 2. Auth / permission

- `get_user_id(event)` returns `None` → `401`. Should not happen on protected routes (gateway 401s first), defensive nonetheless.
- `is_admin(event) == False` on an admin route → `403`.

```python
if not is_admin(event):
    return error("Forbidden — admin access required", 403)
```

### 3. Operational (our fault or downstream)

- DynamoDB `ConditionalCheckFailedException` → **409** (conflict) or domain-specific (out of stock → 409 with German message).
- PayPal `requests.exceptions.RequestException` → **502** (we're a gateway).
- Anything else → **500** with a generic message.

```python
try:
    sfn.start_sync_execution(...)
except Exception as e:
    print(f"Workflow execution failed: {e}")
    return error("Order processing failed", 500)
```

## Response shape

Always built via `shared.response`:

```python
{
  "statusCode": <int>,
  "headers": {"Content-Type": "application/json"},
  "body": "<JSON string>"
}
```

`success(body, status_code=200)` and `error(message, status_code=400)` enforce this.

## What gets logged

- The **internal** exception message (`print(f"PayPal capture error: {e}")`).
- Enough context to identify the entity (order id, user id, product id).
- **Not** the full request body.
- **Not** stack traces unless caught by the very outer `except`.

## What's returned to the client

- The **safe** message — never the raw exception.
- For PayPal failures: `"Failed to capture PayPal payment"` (not the API response).
- For unknown failures: `"Internal server error"`.

## Best-effort vs blocking

Decide per use site whether a failure should bubble or be swallowed:

| Scenario                                  | Behaviour                          |
| ----------------------------------------- | ---------------------------------- |
| Email send (confirmation, status update)  | Swallow + log + report in response |
| Audit log write                           | Swallow + log silently             |
| Coupon `increment_usage` after success    | Swallow + log                       |
| DynamoDB write of the **primary** entity  | Bubble (return 500)                |
| External payment call                     | Bubble (return 502)                |
| Step Functions start                      | Bubble (return 500)                |
| PDF generation in mail attachment         | Catch + fall back to HTML-only      |

The pattern: **observability (audit, mail, counters) must never block the business operation.**

## Step Functions

- Each task has `Retry` + `Catch` config.
- `ValidatePayment`: retry 3× with backoff; catch ALL → `PaymentFailed` (terminal).
- `CreateOrderRecord`: retry 2×; catch ALL → `CompensatePayment` (terminal).
- `UpdateInventory`: no retry (the conditional write is the authoritative step); catch ALL → `CompensateOrder` (terminal).
- `SendConfirmation`: no retry; catch ALL → `OrderCompleted` (success — mail failure is non-fatal).

Compensation states are **Fail** today (manual cleanup). See [technical-debt/risks.md](../technical-debt/risks.md) #1.

## Frontend

- Service methods return `Observable<T>`; errors are RxJS `error` notifications.
- Components handle errors with `catchError` or via the `subscribe({ next, error })` pattern.
- Display **the backend's German error message** when present (`error.error?.error`); fall back to a generic localised message.
- Never expose raw stack traces or HTTP status codes to the end user.
- Auth errors (401 / 403) should route to `/auth` or show "Bitte melde dich an".

## Anti-patterns

- **Don't** `except: pass`. Use `except Exception as e: print(...)` minimally.
- **Don't** return 200 with an error body. Status codes are the contract.
- **Don't** translate internal errors literally to the client.
- **Don't** retry inside a Lambda what the workflow can retry for you.
- **Don't** raise for control flow in shared helpers without documenting it.
