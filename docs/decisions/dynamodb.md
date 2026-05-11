# Why DynamoDB

## Decision

All persistent data lives in 10 DynamoDB tables, all PAY_PER_REQUEST, all `DeletionPolicy: Retain`.

## Benefits

- **Single-digit ms reads** at any scale, no warm-up.
- **Pay-per-request** means we pay nothing for empty dev stacks and scale linearly with checkout volume.
- **Atomic conditional writes** (`ConditionExpression`) give us race-free stock decrement and one-shot confirmation-send without external locks.
- **`DeletionPolicy: Retain`** protects production data from accidental stack delete.
- **Native Step Functions integration** — workers can read/write DDB without a connection-pool layer.
- **No schema migrations**. Adding a new field is a write; nullable on existing rows is the default.

## Tradeoffs

- **No JOINs**. The sales dashboard's "stitch orders to product cost" has to scan both tables in Python. Acceptable at this scale.
- **Scans are expensive at scale**. Several Lambdas use `scan()` today (`list_products`, `recent_sales`, `list_orders` for admin, `paypal_webhook` lookup by `paypalOrderId`, `sales_dashboard`). Each is justified at current volume but flagged for replacement past ~10k orders / 1k products.
- **Single-table best practices not followed**. We have 10 logically-distinct tables, not one over-loaded table. Trade-off: easier mental model + per-table IAM at the cost of more tables to provision.
- **Numerics are `Decimal`**. Boto3 rejects Python floats; every Lambda has a `DecimalEncoder` for JSON output and `parse_float=Decimal` for ingestion.

## Key design highlights

| Table         | Why this PK/SK?                                              |
| ------------- | ------------------------------------------------------------ |
| Products      | UUID PK — products are referenced by ID everywhere, list = scan. |
| Orders        | `(userId, orderId)` — "my orders" is a single-partition query. GSI `orderId-index` for admin lookups. |
| OrderFeedback | `(orderId, userId)` — many users could review one order (future-proof). |
| ShopReviews   | `userId` only — one review per customer; resubmit overwrites. |
| Coupons       | `code` PK — O(1) validation at checkout; case normalization done in code. |
| Newsletter    | `email` PK — re-subscribe is idempotent. |
| AuditLog      | `logId` (UUID) — append-only, scan + sort for admin view. |
| Wishlist      | `(userId, productId)` — query all per user, delete a single pair. |
| AdSpend       | `(date, channel)` — one row per (date, channel) tuple. |
| Goals         | `month` (YYYY-MM) — idempotent overwrite. |

## When to revisit

- **Add a GSI on `Orders.paypalOrderId`** — webhook lookup is a `Filter`+`Limit=100` scan today. Cheap fix when it starts to bite.
- **Replace `Orders.scan()` for admin listing** with a `paymentStatus-createdAt-index` GSI + pagination.
- **Precomputed daily summary table** for the sales dashboard once orders > ~100k.
- **Migrate to single-table** only if we discover access patterns that need multi-entity queries in one shot (currently we don't).
