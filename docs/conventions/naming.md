# Naming Conventions

## AWS resource names

All physical names are scoped by environment so dev and prod can coexist in one account.

| Resource type   | Pattern                                        | Example                              |
| --------------- | ---------------------------------------------- | ------------------------------------ |
| CloudFormation  | `yazan-shop-${env}`                            | `yazan-shop-prod`                    |
| Lambda          | `yazan-shop-<verb>-<noun>-${env}`              | `yazan-shop-paypal-capture-prod`     |
| DynamoDB        | `yazan-shop-<resource>-${env}`                 | `yazan-shop-orders-prod`             |
| S3 (frontend)   | `yazan-shop-frontend-${env}-${AWS::AccountId}` |                                      |
| S3 (images)     | `yazan-shop-images-${env}-${AWS::AccountId}`   |                                      |
| Cognito Pool    | `yazan-shop-${env}`                            |                                      |
| Cognito Client  | `yazan-shop-web-${env}`                        |                                      |
| State Machine   | `yazan-shop-order-workflow-${env}`             |                                      |
| Log Group       | `/aws/vendedlogs/states/yazan-shop-order-workflow-${env}` |                          |

## Python (backend)

- **Modules / files**: `snake_case.py` matching the handler verb-noun (e.g. `update_inventory.py`).
- **Functions / variables**: `snake_case`.
- **Private helpers**: `_leading_underscore`.
- **Classes** (rare — usually only `DecimalEncoder`): `PascalCase`.
- **Constants**: `UPPER_SNAKE_CASE` at module top (`MAX_ITEMS_PER_ORDER = 50`, `ALLOWED_STATUSES = {...}`).
- **Handler entry point** is always `handler(event, context)` — match SAM's `<file>.handler`.

## TypeScript (frontend)

- **Files**: `kebab-case.ts` (e.g. `auth.service.ts`, `cart.component.ts`).
- **Classes**: `PascalCase` (`AuthService`, `CartComponent`).
- **Interfaces**: `PascalCase`, no `I` prefix (`Order`, `AuthUser`, `CreateOrderRequest`).
- **Properties / methods**: `camelCase`.
- **Constants**: `UPPER_SNAKE_CASE` (`IDLE_LOGOUT_MS`, `REMEMBER_FLAG_KEY`).
- **Observables**: trailing `$` (`currentUser$`).

## DynamoDB attributes

- **Identifiers**: `userId`, `orderId`, `productId` — camelCase, never `user_id`.
- **Timestamps**: `createdAt`, `updatedAt`, `confirmationSentAt` (ISO 8601 strings).
- **Boolean**: `active`, `archived`, `confirmationSent` (positive sense; default `False`).
- **Money fields**: `subtotal`, `discount`, `shipping`, `total`, `refundedAmount`, `price`, `cost` (Decimal in DDB, float over JSON).
- **Status fields**: `orderStatus`, `paymentStatus`, both lowercase string enums.
- **Lists**: plural noun — `items`, `images`, `statusHistory`.

## HTTP routes

- **Plural collection nouns**: `/products`, `/orders`, `/reviews`, `/coupons`, `/wishlist` (`wishlist` is singular by tradition — keep it).
- **Path params** use camelCase token names: `/orders/{orderId}`, `/wishlist/{productId}`, `/admin/coupons/{code}`.
- **Sub-resources** by suffix: `/orders/{orderId}/feedback`, `/orders/{orderId}/note`, `/products/{id}/related`.
- **Admin namespace** is `/admin/...` and always JWT-gated to admin group.

## Coupon codes

- Normalized via `shared.coupons.normalize_code`: UPPER, trim, ≤32 chars.
- System-issued: prefix + 6 ambiguity-free chars, e.g. `WELCOME-A3K7Q9`.
- Admin-issued: free-form within the same length / charset cap.

## Git

- **Branches**: short, kebab-case, prefixed by intent (`fix-checkout-coupon-race`, `feat-newsletter`). Optional but consistent.
- **Commits**: imperative subject, ≤72 chars; body wraps to ~80.
- **PR titles**: same as commit title style.

## Environment variables

- `UPPER_SNAKE_CASE` everywhere.
- Table names end with `_TABLE` (e.g. `ORDERS_TABLE`, `AUDIT_TABLE`).
- Optional vars default to `""` and are checked at read-time (`if not COUPONS_TABLE: return None`).

## CloudFormation logical IDs

- `PascalCase`, no separators.
- Suffix Lambda resources with `Function` (`CreateOrderFunction`).
- Suffix tables with `Table` (`OrdersTable`).
- IAM roles end with `Role` (`OrderWorkflowRole`).
- Log groups end with `LogGroup`.
