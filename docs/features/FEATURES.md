# Feature Inventory

Status legend: **stable** = used in prod, working / **partial** = built but missing tests or rough edges / **risky** = known fragility / **untested** = no automated coverage.

---

## Catalog

### Product browsing

- **Purpose**: anonymous browsing of products + detail page.
- **Frontend**: `features/products/product-list.component.{ts,html,scss}`, `product-detail.component.*`.
- **Backend**: `lambdas/products/list_products.py`, `get_product.py`, `related_products.py`.
- **Dependencies**: DynamoDB `ProductsTable`.
- **Status**: stable. Listing covers ≤200 SKUs comfortably; past 1k SKUs the scan becomes costly.

### Product management (admin)

- **Purpose**: admin CRUD for products incl. image upload.
- **Frontend**: `features/admin/admin.component.*` (single monolith — see [conventions/frontend.md](../conventions/frontend.md)).
- **Backend**: `lambdas/products/create_product.py`, `update_product.py`, `delete_product.py`, `generate_upload_url.py`.
- **Dependencies**: Cognito admin group, DynamoDB `ProductsTable`, S3 `ProductImagesBucket`.
- **Status**: stable. Delete cleans up images from S3.

---

## Cart & Checkout

### Cart

- **Purpose**: local-only shopping cart.
- **Frontend**: `features/cart/cart.component.*`, `core/services/cart.service.ts`, persisted via `state/cart/` localStorage helper.
- **Backend**: none.
- **Status**: stable. Cart survives reloads but not browser changes / clears.

### Checkout (PayPal)

- **Purpose**: end-to-end paid checkout via PayPal.
- **Frontend**: `features/checkout/checkout.component.*`, `core/services/paypal.service.ts`.
- **Backend**: `lambdas/paypal/paypal_create.py`, `paypal_capture.py`, `lambdas/workflow/*` (Step Functions).
- **Dependencies**: PayPal REST v2, DynamoDB `Orders + Products + Coupons`, Step Functions `OrderWorkflow`, SES.
- **Status**: **stable + critical** — see [CRITICAL_SYSTEMS.md](./CRITICAL_SYSTEMS.md).

### Checkout (bank transfer)

- **Purpose**: order placed with payment by bank transfer.
- **Frontend**: same checkout component, selects `paymentMethod: 'bank_transfer'`.
- **Backend**: `lambdas/orders/create_order.py` → runs the workflow synchronously via `sfn.start_sync_execution`.
- **Status**: partial — no automated reconciliation; admin sees `paymentMethod: 'bank_transfer'` orders separately.

### Coupon redemption

- **Purpose**: percent or fixed-amount discount at checkout.
- **Frontend**: `core/services/coupon.service.ts` + checkout component.
- **Backend**: `lambdas/coupons/validate_coupon.py` (preview), enforced in `paypal_create` + `create_order`.
- **Dependencies**: DynamoDB `CouponsTable`.
- **Status**: stable. Server-side re-validation prevents client tampering.

---

## Orders

### My orders (customer)

- **Purpose**: customer reviews own order history with status timeline.
- **Frontend**: `features/orders/my-orders.component.*`.
- **Backend**: `lambdas/orders/list_orders.py` (auto-filters by `userId` for non-admin).
- **Status**: stable.

### Order feedback

- **Purpose**: post-delivery rating + comment.
- **Frontend**: surfaced inside `my-orders` after `orderStatus=delivered`.
- **Backend**: `lambdas/orders/create_feedback.py`, `get_feedback.py`, `lambdas/admin/list_feedback.py`.
- **Dependencies**: DynamoDB `OrderFeedbackTable`, SES (notifies admin).
- **Status**: stable.

### Order note (customer)

- **Purpose**: customer-editable free-form note attached to an order (e.g. "please leave at neighbour").
- **Backend**: `lambdas/orders/update_order_note.py`. Notifies admin via SES.
- **Status**: stable.

### Admin order status + tracking + invoice

- **Purpose**: lifecycle transitions `pending → paid → shipped → delivered → returned`; sends customer mail; attaches a PDF invoice on `shipped`.
- **Backend**: `lambdas/admin/update_order_status.py`, `shared/invoice.py`, `shared/mail.py`.
- **Dependencies**: DynamoDB Orders GSI `orderId-index`, SES.
- **Status**: stable. PDF generation failure falls back to plain HTML mail.

### Admin refund

- **Purpose**: full or partial refund of a paid order.
- **Backend**: `lambdas/admin/refund_order.py` → PayPal capture refund → DynamoDB → customer mail → audit.
- **Status**: stable. Bank-transfer orders are flagged `refunded` without money movement (manual bank op).

### Admin CSV export

- **Purpose**: download all orders as CSV.
- **Backend**: `lambdas/admin/export_orders_csv.py`.
- **Status**: stable.

---

## Marketing / engagement

### Newsletter + welcome coupon

- **Purpose**: email signup → mint single-use €5 coupon, 60-day validity.
- **Backend**: `lambdas/newsletter/subscribe.py`, `unsubscribe.py`.
- **Dependencies**: DynamoDB `NewsletterTable + CouponsTable`, SES.
- **Status**: stable. Idempotent re-subscribe (resends existing code).

### Shop reviews

- **Purpose**: "Trustpilot-style" testimonials. One per customer, overwriting on resubmit.
- **Frontend**: `features/reviews/*`.
- **Backend**: `lambdas/reviews/submit_review.py`, `list_reviews.py`, `get_my_review.py`, `admin_list_reviews.py`, `delete_review.py`.
- **Status**: stable. Admin moderates by deleting offenders.

### Wishlist

- **Purpose**: per-customer favourites list.
- **Frontend**: `features/wishlist/wishlist.component.*`, `core/services/wishlist.service.ts`.
- **Backend**: `lambdas/wishlist/{add,list,remove}_*.py`.
- **Status**: stable.

### Recent sales social proof

- **Purpose**: anonymised "Anna aus B. hat … gekauft" widget on storefront.
- **Frontend**: `features/social-proof/`.
- **Backend**: `lambdas/public/recent_sales.py` (unauthenticated, ≤7d window, top 20).
- **Status**: stable but **scan-based** — see [technical-debt/scalability.md](../technical-debt/scalability.md).

### Recently viewed

- **Purpose**: localStorage-only "you recently viewed" widget on the storefront.
- **Frontend**: `features/recently-viewed/`, `core/services/recently-viewed.service.ts`.
- **Backend**: none.
- **Status**: stable.

### Trust badges

- **Purpose**: static visual trust elements (DHL, secure payment, EU…) shown on PDP and checkout.
- **Frontend**: `features/trust-badges/`.
- **Backend**: none.
- **Status**: stable.

### Cookie banner

- **Purpose**: cookie consent UI.
- **Frontend**: `features/cookie-banner/`.
- **Backend**: none.
- **Status**: partial — banner shows, but no downstream consent-aware analytics yet (no analytics wired up).

### Language switcher

- **Purpose**: surface the language picker; copy is German with English fallback strings.
- **Frontend**: `features/language-switcher/`.
- **Status**: partial — formal i18n framework not adopted.

---

## Account

### Auth pages

- **Purpose**: sign in / sign up / confirm / forgot / reset.
- **Frontend**: `features/auth/auth.component.*`.
- **Backend**: Cognito (no custom Lambda).
- **Status**: stable.

### Account page

- **Purpose**: "Mein Konto" — profile + GDPR export download.
- **Frontend**: `features/account/account.component.*`.
- **Backend**: `lambdas/gdpr/export_my_data.py`.
- **Status**: stable.

### GDPR data export (Art. 15)

- **Purpose**: single-shot JSON containing identity + orders + feedback + reviews + wishlist.
- **Backend**: `lambdas/gdpr/export_my_data.py` (30 s timeout).
- **Status**: stable.

### Right to be forgotten (Art. 17)

- **Status**: **not implemented as a feature** — handled manually by admin. See [technical-debt/risks.md](../technical-debt/risks.md).

---

## Admin / business

### Admin panel

- **Purpose**: one-stop admin UI: orders, products, coupons, reviews, ad spend, monthly goals, audit log.
- **Frontend**: `features/admin/admin.component.*` — monolithic component, expanding rows for details. Reads `?order=<id>` query param to deep-link to a specific order.
- **Status**: **risky** — component bloat; see [technical-debt/coupling.md](../technical-debt/coupling.md).

### Sales dashboard

- **Purpose**: revenue, profit, AOV, ROAS, goal progress, top products, dead stock, low stock, return rate, last-30 sparkline.
- **Frontend**: `features/dashboard/dashboard.component.*`.
- **Backend**: `lambdas/admin/sales_dashboard.py` (scans Orders + Products + AdSpend + Goals; 30 s timeout).
- **Status**: stable; scan-based — replace with a precomputed summary table past ~100k orders.

### Coupons admin

- **Purpose**: CRUD coupons.
- **Backend**: `lambdas/coupons/admin_coupons.py` (multi-route Lambda).
- **Status**: stable.

### Ad spend + goals

- **Purpose**: enter daily ad spend by channel; set monthly profit goals.
- **Backend**: `lambdas/admin/admin_insights.py` (multi-route Lambda).
- **Status**: stable.

### Audit log

- **Purpose**: admin views append-only log of admin actions.
- **Backend**: `lambdas/admin/list_audit.py`, write side is `shared.audit.log`.
- **Status**: stable.

### Seed products

- **Purpose**: bootstrap a fresh stack with a baseline catalog.
- **Backend**: `lambdas/admin/seed_products.py`.
- **Status**: stable; intended for dev / first-deploy.

---

## Static / Legal

### Legal pages

- **Purpose**: Impressum, Datenschutz, AGB, Versand, FAQ.
- **Frontend**: `features/legal/legal.component.*`, routed by `data.page`.
- **Status**: stable.

---

## Features that are **not** in the system

These appear in the doc-prompt's suggested API groups but **do not exist** in this codebase. Documented to prevent hallucination.

- **Referrals** — no referral Lambdas, no DynamoDB table.
- **Tickets / support** — no ticket system.
- **Subscriptions / recurring billing** — checkout is one-shot.
- **Multi-currency** — hard-coded EUR.
- **Multi-warehouse / shipping rates** — `shipping = 0` everywhere.
