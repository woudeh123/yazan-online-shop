# DynamoDB Backup & Recovery

How we back up data in DynamoDB and how to restore it when something goes wrong.

Written so a junior engineer with a fresh laptop and AWS CLI access can do the recovery without anyone holding their hand.

---

## What's protected (and how)

We have **two layers** of protection, deployed via **two separate stacks**.

| Layer | What it gives you | Retention | Stack / file | Cost |
|---|---|---|---|---|
| **Point-In-Time Recovery (PITR)** | Restore any table to **any second** in the window | **35 days** | `yazan-shop-{dev,prod}` (per-table in `backend/template.yaml`) | ~$0.20 / GB-month per table |
| **AWS Backup weekly snapshots** (prod only) | Restore to a **Sunday 03:00 UTC** snapshot | **90 days** | `yazan-shop-backup-prod` (`backend/template-backup.yaml`) | Cents per GB |

All 12 tables are covered:

`yazan-shop-products`, `yazan-shop-orders`, `yazan-shop-order-feedback`,
`yazan-shop-reviews`, `yazan-shop-coupons`, `yazan-shop-newsletter`,
`yazan-shop-audit`, `yazan-shop-wishlist`, `yazan-shop-ad-spend`,
`yazan-shop-goals`, `yazan-shop-todos`, `yazan-shop-tickets`.

> **Dev** only has PITR. The weekly snapshot stack is prod-only — no business reason to pay for long-term dev snapshots.

> **Why two stacks?** A backup-config failure must NOT roll back the app stack. They have completely different change cadences (app: daily; backup: maybe once a year), and isolating them is the standard pattern for shared-fate-free deploys.

## Deploying the backup stack

The backup stack is deployed independently of the daily prod deploys. Re-deploy is only needed when the schedule, retention, or selected tables change — not on every app release.

Two CloudFormation stacks are involved (deployed in order by the workflow):

| Stack | Template | Purpose |
|---|---|---|
| `yazan-shop-backup-iam-prod` | `backend/template-backup-iam.yaml` | Side-car inline policy that grants `backup:*` to the existing deploy role. **Must exist before** the backup stack can create the vault. |
| `yazan-shop-backup-prod` | `backend/template-backup.yaml` | BackupVault + BackupPlan + BackupRole + BackupSelection. |

### Option A — GitHub Actions (preferred)

The [`Deploy Backup Stack (Prod)`](../../.github/workflows/deploy-backup.yml) workflow handles both stacks:

- **Auto-trigger**: any push to `main` touching `template-backup.yaml`, `template-backup-iam.yaml`, or the workflow file.
- **Manual re-run**: GitHub → Actions → `Deploy Backup Stack (Prod)` → `Run workflow`.

It uses the existing OIDC role (`vars.AWS_DEPLOY_ROLE_ARN_PROD`). The job:
1. Deploys `yazan-shop-backup-iam-prod` (adds the `backup:*` inline policy to the deploy role)
2. Waits 15s for IAM propagation
3. Deploys `yazan-shop-backup-prod` (vault + plan + selection)

### Option B — Local CLI (fallback)

```bash
cd backend
# Step 1: extend deploy-role permissions
aws cloudformation deploy \
  --region eu-central-1 \
  --stack-name yazan-shop-backup-iam-prod \
  --template-file template-backup-iam.yaml \
  --capabilities CAPABILITY_NAMED_IAM \
  --no-fail-on-empty-changeset

# Step 2: deploy the backup stack
aws cloudformation deploy \
  --region eu-central-1 \
  --stack-name yazan-shop-backup-prod \
  --template-file template-backup.yaml \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides Environment=prod \
  --no-fail-on-empty-changeset
```

### Verify it succeeded

```bash
aws backup list-backup-plans --query 'BackupPlansList[?BackupPlanName==`yazan-shop-weekly-prod`]'
aws backup list-backup-selections --backup-plan-id <plan-id-from-above>
```

---

## When to use which

Pick the layer with the **most recent** data that's still old enough to be clean.

- "I deleted the wrong order **5 minutes ago**" → **PITR** (restore to 6 minutes ago).
- "Yesterday's bad coupon code caused 200 wrong totals" → **PITR** (restore to before the bad release).
- "We just realized last month's audit log got corrupted" → **AWS Backup** (pick the snapshot from before the corruption).
- "Something happened > 90 days ago" → you cannot restore. Fix forward.

> ⚠️ **DynamoDB never restores in place.** Every restore creates a **new table** with a different name. After restoring, you copy/promote the data — see ["After the restore"](#after-the-restore) below.

---

## Recovery procedure: PITR (last 35 days)

### Option A — AWS Console (easiest)

1. **DynamoDB → Tables → pick the table** (e.g. `yazan-shop-orders-prod`).
2. **Backups** tab → **Restore to point in time**.
3. Enter the target timestamp (UTC). Be conservative — pick **a minute or two before** the bad change.
4. Set the new table name: `yazan-shop-orders-prod-restored-YYYYMMDD-HHMM`.
5. Click **Restore**. The table goes through `Creating` → `Active` (usually 5–20 minutes; longer for big tables).
6. Continue to ["After the restore"](#after-the-restore).

### Option B — CLI (scriptable)

```bash
aws dynamodb restore-table-to-point-in-time \
  --source-table-name yazan-shop-orders-prod \
  --target-table-name yazan-shop-orders-prod-restored-20260512-1430 \
  --restore-date-time 2026-05-12T14:25:00Z
```

Watch the new table come up:

```bash
aws dynamodb describe-table \
  --table-name yazan-shop-orders-prod-restored-20260512-1430 \
  --query 'Table.TableStatus'
```

---

## Recovery procedure: AWS Backup weekly snapshot (prod only)

Use this when PITR's 35-day window has passed, or when you want a known-clean Sunday 03:00 UTC snapshot.

### AWS Console

1. **AWS Backup → Backup vaults → `yazan-shop-backup-prod`**.
2. Find the **Recovery point** you want (each row is one snapshot). They're tagged by source table.
3. Select → **Restore**.
4. **Restored resource type** = DynamoDB; pick a new table name (e.g. `yazan-shop-orders-prod-restored-20260512`).
5. **IAM role**: choose the `yazan-shop-backup-prod` role (already in the stack).
6. Click **Restore backup**. Watch progress in **Jobs → Restore jobs**.
7. Continue to ["After the restore"](#after-the-restore).

### CLI

```bash
# Find the recovery point you want
aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name yazan-shop-backup-prod \
  --by-resource-arn arn:aws:dynamodb:<region>:<acct>:table/yazan-shop-orders-prod

# Restore it
aws backup start-restore-job \
  --recovery-point-arn arn:aws:backup:<region>:<acct>:recovery-point:... \
  --metadata 'TargetTableName=yazan-shop-orders-prod-restored-20260512' \
  --iam-role-arn arn:aws:iam::<acct>:role/yazan-shop-backup-prod \
  --resource-type DynamoDB
```

---

## After the restore

The restore gives you a **new, separate table**. The app is still pointed at the live table. You have **two paths**:

### Path 1 — Targeted row-level fix (preferred)

When only a few rows are wrong, copy them from the restored table back into the live table:

1. **Diff the rows** you care about between live and restored.
   - For a single known PK: `aws dynamodb get-item` on each table and compare.
   - For a small range: a one-off Python script in `backend/scripts/` using boto3 is fine.
2. **Write the corrected rows** back to the live table with `aws dynamodb put-item` or `update-item`.
3. **Audit-log** the manual fix via `AuditLogTable` so we have a record.
4. **Delete the restored table** when done: `aws dynamodb delete-table --table-name <restored>`.

This is the path 95% of the time — small blast radius, no downtime.

### Path 2 — Full table swap (last resort)

When the whole table is corrupted (mass overwrite, accidental DeleteItem of many rows):

1. **Stop writes** to the affected table — set Lambdas with reserved concurrency = 0 if possible, or post a maintenance banner.
2. **Verify the restored table looks right** — spot-check a few PKs.
3. **Rename via stack edit**:
   - In `backend/template.yaml`, change the table's `TableName` to point at the restored name (e.g. `yazan-shop-orders-prod-restored-20260512`).
   - `sam deploy --config-env prod`. Because every table is `DeletionPolicy: Retain`, CloudFormation **does not delete** the old table — it just stops managing it.
   - Lambdas pick up the new name via the `ORDERS_TABLE` env var (re-injected on deploy).
4. **Resume writes** (remove the concurrency cap / banner).
5. Once you're confident, manually delete the old, corrupted table.

> ⚠️ **GSIs do not transfer.** PITR / AWS Backup restores the **base table**; you need to **re-create any Global Secondary Indexes** afterwards (currently only `OrdersTable.orderId-index`). Do it before swapping in Path 2:
> ```bash
> aws dynamodb update-table --table-name <restored> --attribute-definitions ... \
>   --global-secondary-index-updates '[{"Create": {...}}]'
> ```

---

## Pre-migration on-demand backup

Before any risky data migration (mass updates, schema change, dropping an attribute), take an on-demand snapshot so you have a fixed point to roll back to without depending on PITR timing:

```bash
aws dynamodb create-backup \
  --table-name yazan-shop-orders-prod \
  --backup-name pre-migration-20260512
```

These are free to **create** (you pay per GB-month of storage; trivially small) and they live forever until you delete them.

List + delete:

```bash
aws dynamodb list-backups --table-name yazan-shop-orders-prod
aws dynamodb delete-backup --backup-arn <arn>
```

---

## Verifying the setup

Once a quarter, confirm everything's still wired up:

```bash
# 1. PITR should be ENABLED on every table.
for t in products orders order-feedback reviews coupons newsletter audit wishlist ad-spend goals; do
  echo "yazan-shop-$t-prod:"
  aws dynamodb describe-continuous-backups \
    --table-name yazan-shop-$t-prod \
    --query 'ContinuousBackupsDescription.PointInTimeRecoveryDescription.PointInTimeRecoveryStatus'
done
# Expected: every line prints "ENABLED".

# 2. AWS Backup vault should have a recent recovery point (less than 8 days old).
aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name yazan-shop-backup-prod \
  --query 'RecoveryPoints[0].CreationDate'
```

If either fails, the strategy isn't actually protecting us — fix immediately.

---

## What's NOT covered

- **Cognito users** — managed service; if the user pool is deleted, accounts are gone. The pool has `DeletionPolicy: Retain`. There is **no point-in-time** for Cognito.
- **S3 product images** — the bucket does not have versioning. A deleted image is gone. If we start to care, add `VersioningConfiguration: Status: Enabled` to `ProductImagesBucket`.
- **PayPal-side state** — captures and refunds are on PayPal's side; our DDB rows are a mirror. Restoring our table does **not** un-charge or re-charge anyone.
- **Sent SES emails** — already delivered. Apologize via follow-up.

---

## Related runbooks

- [rollback.md](./rollback.md) — code/stack rollback (different from data restore).
- [incident-response.md](./incident-response.md) — broader incident playbooks.
