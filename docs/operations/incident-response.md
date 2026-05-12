# Incident Response Playbooks

For each scenario: how to confirm, immediate mitigation, root-cause investigation, recovery.

## General incident steps

1. **Confirm** the issue is real (not a one-customer browser problem).
2. **Mitigate** — roll back, throttle, or set a maintenance banner if you can.
3. **Investigate** in CloudWatch Logs / Step Functions console.
4. **Recover** — fix forward or roll back.
5. **Postmortem** — write 1 page: what happened, why, what we'll change.

---

## Scenario: customers cannot pay (PayPal capture failing)

**Confirm**:
- CloudWatch Logs Insights on `/aws/lambda/yazan-shop-paypal-capture-prod`:
  ```
  fields @timestamp, @message
  | filter @message like /capture error/
  | sort @timestamp desc
  ```
- Check API GW 5xx metric on `/paypal/capture-order`.

**Mitigate**:
- If our code is at fault → roll back ([rollback.md](./rollback.md)).
- If PayPal is down (status.paypal-status.com) → set a banner via a one-line `index.html` edit + invalidation, OR push a feature-flag-style change to disable the PayPal button and fall back to bank transfer.

**Investigate**:
- Specific PayPal error code in logs (e.g. `INSTRUMENT_DECLINED`, `INVALID_RESOURCE_ID`).
- Recent deploy diff (was anything in `paypal_capture.py` changed?).

**Recover**:
- For orders stuck in `pending` with a PayPal `paypalOrderId`, an operator can manually invoke the `paypal_capture` Lambda via the AWS console with a hand-built event to retry.
- For orders captured but workflow failed, see "Workflow stuck" below.

---

## Scenario: DynamoDB throttling

**Confirm**:
- CloudWatch metric `ThrottledRequests` on the specific table.

**Mitigate**:
- Switch the table to **Provisioned** with high WCU/RCU for the duration of the spike (via AWS console; takes minutes).
- Or throttle the upstream Lambda by setting reserved concurrency to a low number — slows clients but protects DDB.

**Investigate**:
- Which table is throttling? Which Lambda is the hot caller?
- Sometimes a scan-heavy admin endpoint is the cause; ask the admin to back off.

**Recover**:
- Once back to baseline, return to PAY_PER_REQUEST.
- File a permanent fix (GSI or precomputed summary).

---

## Scenario: Cognito sign-in failures

**Confirm**:
- AWS Console → Cognito → User Pool → Metrics → `SignInFailures`.
- Test sign-in yourself.

**Mitigate**:
- If account is locked due to MFA misconfig: temporarily set `PreventUserExistenceErrors` to disabled to get clearer errors (DON'T leave it that way).
- If pool itself has issues, all you can do is wait — Cognito is managed.

**Investigate**:
- Were User Pool / Client settings recently changed?
- Did `ALLOW_USER_SRP_AUTH` get removed from the client?
- Did the `audience` on the API GW JWT authorizer get changed?

**Recover**:
- Revert any recent Cognito-related changes via `sam deploy` of the previous template.

---

## Scenario: Step Functions executions are failing

**Confirm**:
- AWS Console → Step Functions → `yazan-shop-order-workflow-prod` → Executions → filter by FAILED.
- CloudWatch Logs `/aws/vendedlogs/states/yazan-shop-order-workflow-prod`.

**Mitigate**:
- If `ValidatePayment` failures: PayPal probably has the order in a weird state. Don't restart automatically; the customer will need a refund.
- If `UpdateInventory` failures: product was deleted between `paypal_create` and capture. Refund the order, restore the product, communicate to customer.
- If `CreateOrderRecord` failures: DynamoDB issue — see throttling above.

**Investigate**:
- Open the failed execution, look at the input + the `cause` of the Fail state.

**Recover**:
- **Manual re-run**: open the execution, copy the input JSON, click "New execution" with that input. The workflow is idempotent for everything except `SendConfirmation` (which has its own claim).
- Update affected orders manually via the admin UI.

---

## Scenario: SES bouncing all mail

**Confirm**:
- SES console → identity → sending stats.
- CloudWatch Logs filtered on `mail send failed` or `customer email failed`.

**Mitigate**:
- Confirm the verified identity is still in `Success` status.
- Confirm DKIM CNAMEs (`SESDkim*Record`) still resolve.
- If we're in SES sandbox, request production access urgently.

**Investigate**:
- Compare `Bounce` rate with `Complaint` rate — if either >5%, AWS may have paused sending.
- Check the SES suppression list.

**Recover**:
- Manually resend status-change mails via admin UI once SES is back.
- Confirmation mails are NOT auto-resent today (see [technical-debt/risks.md](../technical-debt/risks.md) #10).

---

## Scenario: prod stack failed deploy (CloudFormation `UPDATE_ROLLBACK_FAILED`)

**Confirm**:
- CloudFormation console → stack → Events tab.

**Mitigate**:
- Almost always a stuck Lambda or DDB GSI update. Find the problem resource.
- Don't manually delete prod resources without checking `DeletionPolicy`.

**Investigate / Recover**:
- Continue rollback: `aws cloudformation continue-update-rollback --stack-name yazan-shop-prod --resources-to-skip <stuck-resource>` (use only on stuck DDB or Lambda alias).
- If that fails: open AWS Support; do not force-delete the stack.

---

## Scenario: customer claims unauthorized charge

**Confirm**:
- Look up order via admin UI (`/admin?order=<id>`).
- Verify `paypalCaptureId` matches PayPal's record.
- Check `AuditLogTable` for any related admin actions.

**Mitigate**:
- Refund via `/admin/orders/{id}/refund` (or PayPal dashboard if our refund Lambda is down).

**Investigate**:
- Pull the customer's full order history; look for compromise indicators.
- Force Cognito password reset for the user.

---

## Scenario: data integrity issue (suspected duplicate order, wrong total)

**Confirm**:
- Pull the row(s) from `OrdersTable` (`scan` by orderId GSI or by createdAt window).
- Look at `statusHistory` — every transition has a timestamp and note.

**Mitigate**:
- If duplicate order: refund one of them. The customer keeps the other.
- If wrong total: refund the delta (`amount` partial refund supported by `refund_order`).

**Investigate**:
- `paypal_capture` returns 400 if already captured — so a true duplicate at our end is unlikely from the FE flow.
- Race condition between webhook and capture? Both are idempotent updates, so worst case is a single extra DDB write of the same value.

---

## Postmortem template

Keep it short, blameless.

```
## What happened
<one paragraph>

## Impact
<who was affected, for how long, how much money>

## Timeline
- HH:MM — alarm
- HH:MM — confirmed
- HH:MM — mitigated
- HH:MM — recovered

## Root cause
<one paragraph>

## Action items
- [ ] short-term fix
- [ ] permanent fix (test, alarm, refactor)
```

Store under `docs/postmortems/YYYY-MM-DD-<slug>.md` (create the folder when you need it).
