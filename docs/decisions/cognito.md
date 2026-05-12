# Why Cognito

## Decision

Cognito User Pool for end-user auth + group-based admin authorization. No third-party IdP.

## Benefits

- **Zero custom auth code**. SRP, refresh, password reset, email confirmation are all SDK calls.
- **JWT authorizer at API Gateway** rejects bad tokens before Lambda even runs.
- **Group → claim** out of the box. `cognito:groups` flows into the JWT; the backend reads it via `is_admin(event)`.
- **AWS-native**. No external dependency to break independently; pricing scales linearly per MAU.
- **Anti-enumeration**. `PreventUserExistenceErrors: ENABLED` returns the same error for unknown user vs. wrong password.

## Tradeoffs

- **No native social login enabled**. Adding "Sign in with Google" later means wiring Cognito identity providers and an OAuth redirect — non-trivial.
- **Cognito-sent emails are spartan**. Confirmation / reset codes use AWS-default templates. To brand them we'd need a `CustomMessage` Lambda trigger.
- **Group membership is binary**. The shop has one privileged group (`admin`). Adding "support" / "logistics" roles needs more groups + per-route gates in each Lambda.
- **Refresh token caps at 1 day** (our config). Re-login after 24h is intentional — see `template.yaml` near `RefreshTokenValidity`.
- **Vendor lock-in**. Migrating users out of Cognito requires a `ForgotPassword`-style reset loop (passwords can't be exported).

## Operational implications

- Admin promotion is a manual console step (Cognito → User Pool → Add to group). No API for it; that's a deliberate friction.
- The frontend's `SwitchableCognitoStorage` is the only nuanced piece — see [architecture/authentication.md](../architecture/authentication.md#storage).
- Cognito-emitted emails count toward SES quota when the User Pool is configured with our SES domain; today the pool uses the default Cognito mailer.

## Limitations / when to revisit

- **MFA off** by default. We don't require TOTP / SMS MFA for admins — a clear hardening step.
- **Password policy is moderate** (≥8, lower, upper, digit, no symbol). Acceptable for a small shop; raise it once we add high-privilege staff accounts.
- **Anti-bot is not configured**. Cognito's optional WAF integration would let us slow brute-force / scraper sign-ups.
- The frontend stores tokens in `local|sessionStorage`. XSS = full account takeover. Mitigated by Angular's default escaping; no `[innerHTML]` of user input.
