# User / Account API

User identity is fully managed by Cognito (see [authentication.md](./authentication.md)). Custom endpoints below are everything user-facing **apart** from auth.

## `GET /account/export` — GDPR Art. 15 export

- **Lambda**: `lambdas/gdpr/export_my_data.py`
- **Auth**: user
- **Timeout**: 30 s
- **Request flow**:
  1. `Orders.query(userId)` — all the user's orders.
  2. Per order: `OrderFeedback.get_item((orderId, userId))`.
  3. `ShopReviews.get_item({userId})`.
  4. `Wishlist.query(userId)`.
- **Returns**: one JSON blob:
  ```json
  {
    "exportedAt": "ISO",
    "identity": {"userId": "...", "email": "...", "name": "..."},
    "orders": [...],
    "orderFeedback": [...],
    "shopReview": {...} | null,
    "wishlist": [...]
  }
  ```
- **Errors**: per-table failures are caught and logged; export proceeds with what it has.

## `POST /reviews` — Submit shop review

- **Lambda**: `lambdas/reviews/submit_review.py`
- **Auth**: user
- **Body**: `{"rating": 1-5, "comment": "STR (≤1000)"}`.
- **Notable**: one row per user (`PK = userId`). Submitting again **overwrites** the previous review, with `createdAt` preserved via `if_not_exists`.

## `GET /reviews/me` — My review (or null)

- **Lambda**: `lambdas/reviews/get_my_review.py`
- **Auth**: user

## `GET /reviews` — Public list

- **Lambda**: `lambdas/reviews/list_reviews.py`
- **Auth**: **public**
- Used by the storefront's review carousel.

## Wishlist endpoints

| Method | Path                       | Lambda                                     |
| ------ | -------------------------- | ------------------------------------------ |
| POST   | `/wishlist`                | `lambdas/wishlist/add_to_wishlist.py`      |
| GET    | `/wishlist`                | `lambdas/wishlist/list_wishlist.py`        |
| DELETE | `/wishlist/{productId}`    | `lambdas/wishlist/remove_from_wishlist.py` |

All user-auth'd. `list_wishlist` joins on `Products` to return full product objects.

## Newsletter endpoints

| Method | Path                        | Lambda                                  | Auth   |
| ------ | --------------------------- | --------------------------------------- | ------ |
| POST   | `/newsletter/subscribe`     | `lambdas/newsletter/subscribe.py`       | public |
| GET    | `/newsletter/unsubscribe`   | `lambdas/newsletter/unsubscribe.py`     | public |

Signup mints a `WELCOME-XXXXXX` single-use coupon (60-day validity). Re-subscribing is idempotent.

## Coupon validation (preview)

- **`POST /coupons/validate`**
- **Lambda**: `lambdas/coupons/validate_coupon.py`
- **Auth**: user (deliberate — anonymous bots shouldn't brute-force the namespace).
- **Body**: `{"code": "STR", "subtotal": 1234.5}`.
- **Returns**: `{code, type, value, discount, subtotal, newTotal}`.
- **Errors**: 404 with localised reason (`Code nicht gefunden.` / `Code ist abgelaufen.` / `Code wurde bereits zu oft eingelöst.`).

## Right to be forgotten (GDPR Art. 17)

**Not implemented as a self-service endpoint.** Admin must currently:

1. Delete user from Cognito.
2. Manually delete rows from `Orders`, `OrderFeedback`, `ShopReviews`, `Wishlist` keyed by the user's `userId`.

See [technical-debt/risks.md](../technical-debt/risks.md).
