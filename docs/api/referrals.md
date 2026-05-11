# Referrals API

**Not implemented.**

There is no referral feature in this codebase:

- No `lambdas/referrals/` group.
- No `Referrals` DynamoDB table.
- No frontend `features/referrals/` directory.
- No referral-related routes in `template.yaml`.

This page exists so future AI sessions don't hallucinate referral endpoints based on prompt context.

## If you build it

Likely shape:

- DynamoDB table `Referrals` keyed by `(referrerUserId, refereeUserId)` with a GSI on `refereeUserId` for "who referred me?".
- A Lambda group `lambdas/referrals/` for create / list / commission computation.
- Hook into `OrderWorkflow.SendConfirmation` or a new post-confirmation state to credit the referrer.
- An admin moderation surface for fraud (self-referrals, account farms).

See [decisions/architecture-tradeoffs.md](../decisions/architecture-tradeoffs.md) for similar feature additions.
