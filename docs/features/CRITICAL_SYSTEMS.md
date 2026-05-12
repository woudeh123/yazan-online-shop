# Critical Systems

System tier defines blast radius, monitoring need, and rollback urgency.

---

## Tier 1 — Business critical

If broken, the shop cannot take orders or charges customers incorrectly.

### Cognito + JWT authorizer

- **Blast radius**: every authenticated endpoint stops working. Login flow breaks.
- **Monitoring**: Cognito error metrics; API GW 401/403 rate.
- **Rollback**: rolling forward a code fix is the only option (Cognito user pool itself is `Retain` and stable; the change is almost always client-side).

### PayPal checkout (create + capture)

- **Components**: `paypal_create.handler`, `paypal_capture.handler`, `paypal/checkout.component.*`, frontend PayPal SDK.
- **Blast radius**: revenue stops. Customers see PayPal popup but no order is created.
- **Monitoring**: Lambda errors on `paypal-*`, PayPal 4xx/5xx in logs.
- **Rollback**: easy — revert the commit, redeploy. PayPal sandbox + live coexist via the `PayPalMode` parameter.

### Step Functions OrderWorkflow

- **Components**: state machine + four worker Lambdas in `lambdas/workflow/`.
- **Blast radius**: paid orders may not get recorded, inventory may not decrement, customers may not get confirmations.
- **Monitoring**: state machine `FAILED` execution count; `OrderWorkflowLogGroup`.
- **Rollback**: workflow definition is in `template.yaml` (inline); rollback = redeploy previous CloudFormation.

### Order creation (`create_order`, `update_inventory`)

- **Blast radius**: orders missing or inventory inconsistent. Conditional stock write is the safety net — if it ever drops, the shop oversells.
- **Monitoring**: `needs_refund_out_of_stock` count; ConditionalCheckFailedException rate.

### Frontend checkout component

- **Blast radius**: customers can't checkout at all even if backend is fine.
- **Monitoring**: none today — manual smoke test after every deploy.

---

## Tier 2 — Operationally important

If broken, business continues but workflows degrade.

### Admin order status + invoice

- **Components**: `update_order_status.handler` + `shared/invoice.py` + SES.
- **Blast radius**: admin can still update orders, but customers don't get tracking/delivery emails or PDF invoices.
- **Monitoring**: `mailSent: false` count.
- **Rollback**: code revert. PDF fallback to HTML mail is already built in.

### Refund flow

- **Component**: `refund_order.handler`.
- **Blast radius**: admin can't refund through the UI — must do it directly in PayPal dashboard.
- **Monitoring**: 502 error rate on `/admin/orders/*/refund`.

### Sales dashboard

- **Component**: `sales_dashboard.handler`.
- **Blast radius**: business reporting broken; no direct customer impact.
- **Monitoring**: 5xx on `/admin/sales-dashboard`.
- **Rollback**: easy.

### Coupons

- **Components**: `validate_coupon.handler`, `admin_coupons.handler`, `shared.coupons`.
- **Blast radius**: existing campaigns stop working; new campaigns can't be created. Customer may bail at checkout if a code they have doesn't apply.

### Sign-up confirmation email

- **Owner**: Cognito (their managed SES).
- **Blast radius**: new customers can't complete sign-up.

### GDPR export

- **Component**: `export_my_data.handler`.
- **Blast radius**: compliance risk if a customer files a Article 15 request and the endpoint is down.

---

## Tier 3 — Cosmetic / nice-to-have

If broken, shop looks worse but functions.

- **Recent sales social proof** (`/recent-sales`) — if scan fails, widget is empty. No customer impact.
- **Wishlist** — losing this is annoying but non-breaking.
- **Shop reviews list** — same.
- **Newsletter signup** — if down, new email leads are lost but checkout works.
- **Trust badges / cookie banner / language switcher** — pure UI.
- **Recently viewed** — localStorage-only.

---

## Blast-radius summary

| System              | What stops if it's down                                       | Hours to fix (typical) |
| ------------------- | ------------------------------------------------------------- | ---------------------- |
| Cognito             | All authenticated flows                                        | depends on cause        |
| PayPal checkout     | Revenue                                                        | <1 (revert)             |
| Step Functions      | Post-payment workflow                                          | <1 (revert)             |
| Admin order status  | Outbound shipping/delivery comms                               | <1 (revert)             |
| Refund              | Admin must use PayPal dashboard                                | <1                      |
| Sales dashboard     | Founder-blind for a day                                        | <1                      |
| GDPR export         | Risk + manual export                                           | <1                      |
| Recent sales        | Empty widget                                                   | <1                      |

## Monitoring recommendations

See [operations/monitoring.md](../operations/monitoring.md) for the recommended CloudWatch alarms. The shop is currently flying blind — Tier 1 should get alarms first.
