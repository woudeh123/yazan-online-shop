# Rollback Procedure

## When to roll back

- Prod smoke test fails after a deploy.
- A new prod metric shows >1% 5xx on `/paypal/*`, `/orders`, or Step Function failures.
- A customer report indicates a regression in checkout / refund / mail.

If symptoms are limited to **dev**, fix forward — no rollback needed.

## Default rollback strategy: revert + redeploy

Revert the offending commit on `main` and let `deploy-prod.yml` deploy the previous code.

```bash
git checkout main
git pull
git revert <bad-commit-sha>          # creates a revert commit
git push origin main
```

`deploy-prod.yml` will run, pytest will run, prod will redeploy the previous code on top.

**Pros**: code change is reviewable, audit trail is clear, no manual CloudFormation tinkering.
**Cons**: ~5 minutes to run.

## Faster: CloudFormation stack rollback

If the previous deploy is still in `UPDATE_ROLLBACK_AVAILABLE` state or you want to undo a deploy *that's currently in progress*:

```bash
aws cloudformation cancel-update-stack --stack-name yazan-shop-prod
# or, if needed:
aws cloudformation rollback-stack --stack-name yazan-shop-prod
```

Use only if you know which Lambda versions you're rolling back to. CloudFormation rollback restores **everything** in the changeset, including IAM, DDB attributes, etc.

## Frontend-only rollback

If the regression is purely in the SPA bundle:

1. In the prod S3 bucket, find the previous deployment's hashed assets (they're still there — only `index.html` was overwritten).
2. Copy the previous `index.html` from a known-good commit:
   ```bash
   git checkout <good-sha> -- frontend/src/environments/environment.prod.ts
   cd frontend && npm ci && npx ng build --configuration=production
   aws s3 cp frontend/dist/yazan-shop/index.html s3://yazan-shop-frontend-prod-<acct>/index.html --cache-control "no-cache, no-store, must-revalidate"
   aws cloudfront create-invalidation --distribution-id <dist> --paths "/index.html"
   ```
3. Confirm via incognito / hard refresh.

## Backend-only rollback for a single Lambda

If only one function regressed (and DDB schema didn't change):

- AWS Console → Lambda → function → **Versions** → set the alias `$LATEST` back to the prior version.
- Cleaner: redeploy via `sam` from the previous commit:
  ```bash
  git checkout <good-sha>
  cd backend && sam build && sam deploy --config-env prod  # uses samconfig.toml
  ```

## Partial rollback risks

- **CloudFormation rollback** undoes **everything** in the failed changeset. If your deploy also created a new DDB table, rollback may try to delete it (blocked by `DeletionPolicy: Retain` — leaving an orphan).
- **DDB schema additions** (new attributes used by the new code) are harmless if the old code ignores them.
- **DDB attribute renames** are dangerous — old code can't read the new name. **Don't rename**; add the new attribute, write both for a release, then drop the old.
- **Cognito User Pool** changes — almost never roll these back. Pools are `Retain` for a reason.
- **API GW route deletions** are visible immediately to clients. A frontend deploy referencing a now-removed route 404s.

## After a rollback

- Pin a Slack/email note: what failed, what we rolled back to, what we're investigating.
- File a follow-up: forward fix on a branch; reland with extra tests after manual validation.
- Update [observability.md](../technical-debt/observability.md) if a missing alarm let this slip through.

## Things you cannot roll back

- **A live PayPal capture**. Refund instead via `/admin/orders/{id}/refund`.
- **A sent SES email**. Apologise via a follow-up.
- **A DynamoDB row that was deleted** by `update_inventory` on stock=0. Restore from PITR — see [backup-recovery.md](./backup-recovery.md) for the procedure.
