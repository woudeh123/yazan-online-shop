# Authentication & Authorization

Stack: **Cognito User Pool** (User SRP) + **API Gateway JWT authorizer**. No custom auth code, no third-party IdP.

## Identity model

- Username = email (`UsernameAttributes: [email]`).
- A user's "admin" status is **group membership** in the `admin` Cognito group. There are no per-feature roles.
- The frontend reads `cognito:groups` from the ID token to render the admin UI; the backend reads `cognito:groups` from API Gateway-decoded JWT claims for authorization.

## Token policy

- **Auth flow**: `ALLOW_USER_SRP_AUTH` + `ALLOW_REFRESH_TOKEN_AUTH` only. No `USER_PASSWORD_AUTH` (passwords never leave the client).
- **Access token**: 1 hour.
- **ID token**: 1 hour (this is what the API actually consumes — JWT authorizer matches against the User Pool Client as audience).
- **Refresh token**: 1 day. After 24 hours offline, the user must re-authenticate. Tight, intentional.
- `PreventUserExistenceErrors: ENABLED` — Cognito returns the same error string for "no such user" and "wrong password" (anti-enumeration).

## Frontend flow

```mermaid
sequenceDiagram
  participant U as User
  participant SPA as Angular SPA
  participant Cog as Cognito
  participant API as API Gateway
  participant L as Lambda

  U->>SPA: sign in (email, password)
  SPA->>Cog: USER_SRP_AUTH challenge
  Cog-->>SPA: id + access + refresh tokens
  SPA->>SPA: store via SwitchableCognitoStorage
  Note over SPA: idle timer (30 min) starts
  SPA->>API: GET /orders<br/>Authorization: Bearer <idToken>
  API->>API: validate JWT (issuer + audience)
  API->>L: invoke with claims in event.requestContext
  L-->>API: 200 + payload
  API-->>SPA: 200
```

### Storage

`SwitchableCognitoStorage` in `frontend/src/app/core/services/auth.service.ts` routes the Cognito SDK's persistence to:

- `localStorage` when "remember me" is **on** — survives browser restart up to the 1-day refresh token cap.
- `sessionStorage` when **off** — wiped on tab close.

The choice is made **before** the SDK writes any token. Old tokens are purged on sign-in to avoid bleed.

### Idle timeout

`AuthService.startIdleWatch()` listens (outside Angular zone, `auditTime(1000)`) to mousemove/keydown/touchstart/click. After **30 min** of no activity it calls `signOut()`.

### Refresh

`refreshSession()` returns the latest user, exchanging the refresh token if needed. Returns `null` if refresh failed → caller routes to `/auth`.

## Backend authorization

API Gateway validates the JWT and exposes claims at:
```
event.requestContext.authorizer.jwt.claims
```

Helpers in `shared.auth`:
- `get_user_id(event)` → `claims.sub`
- `get_user_email(event)` → `claims.email`
- `get_user_name(event)` → `claims.name` (optional)
- `get_user_groups(event)` → list, robust to the multiple shapes API Gateway can serialize `cognito:groups` as (`["admin"]`, `[admin]`, `"admin,users"`).
- `is_admin(event)` → `"admin" in get_user_groups(event)`

**Always** use these helpers — never re-parse JWT claims inline.

## Authorization rules

Each Lambda enforces its own rules; there's no central middleware. Pattern:

```python
def handler(event, context):
    user_id = get_user_id(event)
    if not user_id:
        return error("Unauthorized", 401)
    if needs_admin and not is_admin(event):
        return error("Forbidden — admin access required", 403)
    ...
```

### Endpoint matrix

| Endpoint                          | Public | User | Admin |
| --------------------------------- | :----: | :--: | :---: |
| `GET /products`                   |   ✓    |      |       |
| `GET /products/{id}`              |   ✓    |      |       |
| `GET /products/{id}/related`      |   ✓    |      |       |
| `POST /products` (and PUT/DELETE) |        |      |   ✓   |
| `POST /products/upload-url`       |        |      |   ✓   |
| `POST /orders`                    |        |  ✓   |       |
| `GET /orders` (own — or all if admin) |    |  ✓   |  ✓    |
| `POST /paypal/create-order`       |        |  ✓   |       |
| `POST /paypal/capture-order`      |        |  ✓   |       |
| `POST /paypal/webhook`            |   ✓    |      |       |
| `POST /coupons/validate`          |        |  ✓   |       |
| `GET /reviews`                    |   ✓    |      |       |
| `POST /reviews`                   |        |  ✓   |       |
| `GET /reviews/me`                 |        |  ✓   |       |
| `POST /newsletter/subscribe`      |   ✓    |      |       |
| `GET /newsletter/unsubscribe`     |   ✓    |      |       |
| `POST /wishlist`, `GET/DELETE …`  |        |  ✓   |       |
| `GET /recent-sales`               |   ✓    |      |       |
| `GET /account/export`             |        |  ✓   |       |
| `PATCH /admin/orders/{id}/status` |        |      |   ✓   |
| `POST /admin/orders/{id}/refund`  |        |      |   ✓   |
| `GET /admin/orders/export`        |        |      |   ✓   |
| `GET /admin/audit`                |        |      |   ✓   |
| `GET/POST/DELETE /admin/coupons`  |        |      |   ✓   |
| `GET /admin/sales-dashboard`      |        |      |   ✓   |
| `GET/POST /admin/ad-spend`, …     |        |      |   ✓   |
| `GET/PUT /admin/goal/{month}`     |        |      |   ✓   |
| `DELETE /admin/reviews/{userId}`  |        |      |   ✓   |
| `GET /admin/reviews`              |        |      |   ✓   |

"Public" routes set `Auth.Authorizer: NONE` in `template.yaml`. Everything else is automatically JWT-protected by the API's `DefaultAuthorizer`.

## Admin onboarding

Manual: AWS console → Cognito → User Pool → user → **Add to group** → `admin`. There is no self-service admin enrollment endpoint. Audit-log entries are emitted on every admin mutation via `shared.audit.log(...)`.

## Caveats / non-obvious behavior

- The interceptor only attaches the bearer to URLs that start with `environment.apiUrl`. Other domains (PayPal SDK, etc.) never see the token.
- `paypal_webhook` is **unauthenticated** — verification happens server-side via PayPal's `verify-webhook-signature` API. Sandbox lets failed verifications pass with a log; live blocks them with 403.
- `delete_review` is admin-only by route, but the row key is `userId` — so the admin must paste the offending user's `userId` (looked up via `admin_list_reviews`).
- The Cognito refresh token having a 1-day cap means we have NO "stay logged in indefinitely" option. Deliberate — see `template.yaml` comment near `RefreshTokenValidity`.
