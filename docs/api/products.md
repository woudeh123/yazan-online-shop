# Products API

## `GET /products` — List all

- **Lambda**: `lambdas/products/list_products.py`
- **Auth**: **public**
- **Request flow**: `Products.scan()` → normalises legacy `image` field into `images: []`.
- **DynamoDB**: read.
- **Notable**: full table scan on every call. Acceptable at ≤200 SKUs.

## `GET /products/{id}` — Get one

- **Lambda**: `lambdas/products/get_product.py`
- **Auth**: **public**
- **Returns 404** if missing.

## `GET /products/{id}/related` — Related products

- **Lambda**: `lambdas/products/related_products.py`
- **Auth**: **public**
- **Flow**: in-memory category match against `Products.scan()`.

## `POST /products` — Create

- **Lambda**: `lambdas/products/create_product.py`
- **Auth**: admin
- **Body** (validated):
  ```json
  {
    "name": "STR (≤200)",
    "price": "DEC (0–100000)",
    "cost": "DEC (0–100000, optional)",
    "description": "STR (≤5000)",
    "category": "STR (≤60)",
    "stock": "INT (0–10000)",
    "images": ["URL", ... up to 15]
  }
  ```
- **Errors**: 400 on validation, 500 on DynamoDB error.

## `PUT /products/{id}` — Update

- **Lambda**: `lambdas/products/update_product.py`
- **Auth**: admin
- **Body**: partial-update with the same field rules as create.

## `DELETE /products/{id}` — Delete

- **Lambda**: `lambdas/products/delete_product.py`
- **Auth**: admin
- **Side effect**: deletes the row **and** iterates `images[]` to remove S3 objects (via `S3CrudPolicy`).

## `POST /products/upload-url` — Presigned upload URL

- **Lambda**: `lambdas/products/generate_upload_url.py`
- **Auth**: admin (it has `S3WritePolicy`).
- **Body**: `{"filename": "...", "contentType": "..."}` (validated).
- **Returns**: `{"uploadUrl": "<presigned>", "key": "<s3-key>"}` — frontend PUTs the file directly to S3, then submits the resulting CDN URL via `/products`.

## Shape of a product

```json
{
  "id": "<uuid>",
  "name": "STR",
  "price": 1499.0,
  "cost": 900.0,
  "description": "STR",
  "category": "STR",
  "stock": 5,
  "images": ["https://...", "..."],
  "createdAt": "ISO",
  "updatedAt": "ISO"
}
```

Legacy products may have `image` (singular). `list_products._normalize` migrates this on the fly.
