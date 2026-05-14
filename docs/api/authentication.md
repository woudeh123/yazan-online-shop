# Auth Endpoints

> **Try the API**: the OpenAPI / Swagger portal lives at `https://swagger.<domain>` (prod) and `https://swagger-dev.<domain>` (dev). Paste a Cognito **ID token** into the "Authorize" strip at the top and every "Try it out" call gets `Authorization: Bearer <token>`. See [openapi.md](./openapi.md) for how the spec is generated.

Almost all authentication happens against the Cognito User Pool client from the browser via `amazon-cognito-identity-js`; the backend only **consumes** the resulting JWTs via the API Gateway JWT authorizer. The **one** custom auth Lambda is `lambdas/auth/guest_session.py` — see "Guest checkout" below.

## Guest checkout (passwordless auto-account)

Customers can buy without a visible login/registration step. At checkout a guest enters only their email + shipping address; the SPA calls **`POST /auth/guest-session`** (public, `Authorizer: NONE`) which:

1. If the email already has an account → `409 {accountExists:true}`; the SPA routes the customer to `/auth` to log in (we never silently provision over a real account).
2. Otherwise → `admin_create_user` (invite mail suppressed) + `admin_set_user_password` (permanent random) + `admin_initiate_auth` (`ADMIN_USER_PASSWORD_AUTH`) → returns an Id/Access/Refresh token set.

The SPA adopts those tokens via `AuthService.startGuestSession()` → `cognitoUser.setSignInUserSession()`, so **everything downstream — order creation, PayPal, confirmation email, support tickets — runs on the exact same authenticated path as a normal login.** No order/payment code is guest-aware.

"Optional account creation after purchase" = the guest's account already exists; they just set a password later via the standard forgot-password flow. The checkout success screen shows a "secure your account" CTA. The browser cart is client-side (`localStorage`), shared between guest and logged-in state — there is no separate guest cart to merge.

Requires `ALLOW_ADMIN_USER_PASSWORD_AUTH` on the User Pool Client (set in `template.yaml`).

## How clients authenticate

| Client action     | Cognito SDK call                            | Notes                                                |
| ----------------- | ------------------------------------------- | ---------------------------------------------------- |
| Sign up           | `userPool.signUp(email, password, [name])`  | Cognito sends confirmation code email.                |
| Confirm sign-up   | `user.confirmRegistration(code, true)`      | `true` = force-aliasing.                              |
| Sign in           | `user.authenticateUser(authDetails)`        | USER_SRP_AUTH only — no password sent in clear.       |
| Forgot password   | `user.forgotPassword({ onSuccess, onFailure })` | Cognito sends reset code email.                   |
| Confirm new pwd   | `user.confirmPassword(code, newPassword)`   |                                                       |
| Sign out          | `user.signOut()`                            | Plus local storage clear.                             |
| Refresh           | `user.getSession(cb)`                       | Auto-refreshes if refresh token is still within 1 d.  |

See `frontend/src/app/core/services/auth.service.ts` for the full implementation.

## How the backend reads the identity

API Gateway places decoded JWT claims at:
```
event.requestContext.authorizer.jwt.claims
```

Helpers (`shared/auth.py`):

| Helper                 | Returns                                                 |
| ---------------------- | ------------------------------------------------------- |
| `get_user_id(event)`   | `claims.sub` — stable Cognito identifier (use as PK).   |
| `get_user_email(event)`| `claims.email`.                                         |
| `get_user_name(event)` | `claims.name` (may be missing if not set at sign-up).   |
| `get_user_groups(event)` | `cognito:groups` parsed (robust to several encodings). |
| `is_admin(event)`      | `"admin" in get_user_groups(event)`.                    |

## Token policy

| Token   | TTL     | Where stored on the client                          |
| ------- | ------- | --------------------------------------------------- |
| Access  | 1 hour  | `SwitchableCognitoStorage` (local or session)       |
| ID      | 1 hour  | same — this is what the interceptor sends            |
| Refresh | 1 day   | same — cap means re-login required after 24 h offline|

After **30 min** of frontend inactivity the SPA also auto-logs out (see [architecture/authentication.md](../architecture/authentication.md#idle-timeout)).

## Admin promotion

There is no API for it. Promote a user manually:

1. AWS Console → Cognito → User Pool `yazan-shop-prod` → Users → select user.
2. Add to group `admin`.
3. User must re-login to refresh their ID token (groups are baked into the token).

## Error responses

| Lambda return            | When                                                |
| ------------------------ | --------------------------------------------------- |
| `401 Unauthorized`       | `get_user_id(event)` returns `None` — should not happen on protected routes (gateway 401s first) but covered defensively. |
| `403 Forbidden`          | `is_admin(event) == False` on an admin-only route.   |
| `404 / 400 / 500`        | Standard per-Lambda business errors.                 |
