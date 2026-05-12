# Data Flow & DynamoDB Design

10 DynamoDB tables, all **PAY_PER_REQUEST**, all `DeletionPolicy: Retain`.

## Table-by-table

### `Products` (`yazan-shop-products-${env}`)

- **PK**: `id` (UUID).
- **Access patterns**:
  - GET by id → `get_item`.
  - List all → `scan` (sub-100-item catalog is fine; will need replacement past ~10k).
  - "Related products" → `scan` + in-memory filter by category.
- **Attributes**: `name, price, cost, images[], description, category, stock, createdAt, updatedAt`.
- **Writes**: `create_product` (`put_item`), `update_product` (`update_item`), `delete_product` (`delete_item` + S3 cleanup), `update_inventory` (`update_item` with `ConditionExpression: stock >= qty`).
- **Notable**: when stock drops to 0, `update_inventory.handler` **deletes** the product row.

### `Orders` (`yazan-shop-orders-${env}`)

- **PK**: `userId` (HASH), `orderId` (RANGE).
- **GSI**: `orderId-index` (HASH=orderId, ALL projection) — admin lookups by orderId only.
- **Access patterns**:
  - Customer "my orders" → `Query KeyConditionExpression: userId = ?`.
  - Admin "all orders" → `scan` (no per-status GSI).
  - Admin by orderId → `Query` on the GSI.
  - PayPal webhook by `paypalOrderId` → `scan` with `FilterExpression: paypalOrderId = ?` (Limit=100). Considered acceptable until volume exceeds ~10k orders — see [technical-debt/scalability.md](../technical-debt/scalability.md).
- **Lifecycle (`orderStatus`)**: `pending → paid → shipped → delivered → returned`. Off-paths: `cancelled`, `refunded`, `payment_failed`, `needs_refund_out_of_stock`.
- **History**: `statusHistory[]` accumulated via `list_append(if_not_exists(...))` so every state transition is preserved.

### `OrderFeedback` (`yazan-shop-order-feedback-${env}`)

- **PK**: `orderId` (HASH), `userId` (RANGE).
- One row per (order, user). Customer writes via `POST /orders/{id}/feedback`; admin reads via `GET /admin/orders/{id}/feedback`.

### `ShopReviews` (`yazan-shop-reviews-${env}`)

- **PK**: `userId` only.
- One row per customer; submitting again **overwrites**. Admin deletes by `userId`.

### `Coupons` (`yazan-shop-coupons-${env}`)

- **PK**: `code` (HASH).
- Code normalized in code (`shared.coupons.normalize_code` = uppercased, trimmed, ≤32 chars) so case-collisions are impossible.
- Attributes: `code, type ('percent'|'fixed'), value, createdAt, expiresAt?, maxUses?, usedCount, source?, issuedTo?`.
- `increment_usage` is non-atomic by design (admin can always reset).
- Newsletter writes the row with `ConditionExpression: attribute_not_exists(code)` so collisions throw instead of silently overwriting.

### `Newsletter` (`yazan-shop-newsletter-${env}`)

- **PK**: `email`. Idempotent re-subscribe.
- Attributes: `email, subscribedAt, welcomeCode?, active`.

### `AuditLog` (`yazan-shop-audit-${env}`)

- **PK**: `logId` (UUID).
- Append-only. Scanned + sorted in `list_audit` (admin volume is low).
- Wrapped in try/except — audit failure must never break business operations.
- Attributes: `logId, createdAt, actorUserId, actorEmail, action, targetType, targetId, details{...}`.

### `Wishlist` (`yazan-shop-wishlist-${env}`)

- **PK**: `userId` (HASH), `productId` (RANGE).
- Composite PK lets us query all entries for a user with `Query` and delete a single `(user, product)` pair without scanning.

### `AdSpend` (`yazan-shop-ad-spend-${env}`)

- **PK**: `date` (HASH, "YYYY-MM-DD"), `channel` (RANGE).
- Manual log. One row per (date, channel) tuple. Used by sales dashboard for ROAS / net profit.

### `Goals` (`yazan-shop-goals-${env}`)

- **PK**: `month` (HASH, "YYYY-MM").
- Single profit goal per month. Idempotent overwrite.

## Cross-table operations

### Checkout via PayPal (the only multi-table read+write)

```mermaid
sequenceDiagram
  participant FE as Angular
  participant PCF as PayPalCreateFn
  participant P as Products
  participant C as Coupons
  participant O as Orders
  participant PP as PayPal API

  FE->>PCF: POST /paypal/create-order
  PCF->>P: get_item × N (one per cart item)
  PCF->>P: validate stock
  PCF->>C: get_item (couponCode?)
  PCF->>C: validate active
  PCF->>O: put_item (pending order)
  PCF->>PP: POST /v2/checkout/orders
  PP-->>PCF: paypalOrderId
  PCF->>O: update_item (set paypalOrderId)
  PCF-->>FE: {orderId, paypalOrderId}
```

After capture (`PayPalCaptureFn` → starts OrderWorkflow), the workflow re-updates the order with `paymentStatus=paid`.

### "Recent sales" social proof

`public/recent_sales.handler` `scan`s the Orders table, filters in-memory to paid orders ≤ 7 days old, anonymises (first name + first letter of city), returns top 20. Public, unauthenticated. Costs are bounded by the throttle (25 rps), and the scan is small at current volume.

## Cross-system invariants

- **Money is always recomputed server-side**. The frontend can submit subtotal/discount/total, but `paypal_create.handler` and `create_order.handler` recompute every Decimal from the Products table — a tampered client cannot underpay.
- **Coupon math lives in one place**: `shared.coupons.discount_for`. Checkout preview, PayPal create, and order create all call it.
- **Stock decrement is the source of truth for "sold"**. Conditional write fails → order flagged for refund, not silently retried.
- **Order timestamps** (`createdAt`) are written by the originating Lambda; downstream workflow steps use `if_not_exists(createdAt, ...)` so the time is preserved across retries.
- **Float → Decimal coercion** happens via `json.loads(json.dumps(raw_payload), parse_float=Decimal)` in `create_order_record.py`. Floats from Step Functions JSON payloads would otherwise fail at DynamoDB writes.

## Data retention / GDPR

- All tables have `DeletionPolicy: Retain` — accidental stack deletion does not destroy data.
- `gdpr/export_my_data.handler` fulfils GDPR Art. 15 with a single JSON containing Cognito identity + orders + feedback + reviews + wishlist.
- There is **no automated deletion** for "right to be forgotten" (Art. 17) yet — handled manually by admin via the admin panel.

## What to watch when growing

- Orders scans (admin listing, recent-sales, PayPal webhook lookup, sales-dashboard) are O(table size). Past ~10k orders, introduce GSIs (`paymentStatus-createdAt`, `paypalOrderId`) and / or a nightly precomputed summary table for the dashboard.
- Coupon `usedCount` is non-atomic; if you start running high-frequency campaigns, use a counter shard or `ADD` with optimistic concurrency.
- `ProductsTable.scan()` happens on every list-products call — fine at ≤200 SKUs, problematic past 1k.
