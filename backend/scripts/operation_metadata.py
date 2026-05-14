"""Per-operation OpenAPI metadata.

Keys are `(METHOD, PATH)` exactly as they appear in `template.yaml`.
The generator overlays this on top of auto-discovered paths.

If a route is added to `template.yaml` but missing here, the generator emits
a minimal operation (description from the handler docstring) and prints a
warning so we catch the gap in CI.
"""

from __future__ import annotations

# Operation values can use any OpenAPI 3.1 operation keys. Common keys:
#   summary, description, requestBody, responses, parameters, deprecated.
# The generator injects `tags`, `operationId`, and `security` automatically.

OPERATIONS: dict[tuple[str, str], dict] = {

    # =========================================================================
    # AUTH
    # =========================================================================
    ("POST", "/auth/guest-session"): {
        "summary": "Start a passwordless guest checkout session (public)",
        "description": (
            "Provisions a real Cognito user from just an email so customers "
            "can buy without a visible login/registration step. Returns a "
            "token set the SPA adopts as its session — the rest of the "
            "order / PayPal / email / ticket flow then runs on the normal "
            "authenticated path. If the email already has an account, "
            "responds 409 `{accountExists:true}` instead of hijacking it.\n\n"
            "PUBLIC route (`Authorizer: NONE`) — only side effect is creating "
            "a user with a random unknown password; rate-bounded by the API "
            "stage throttle. Implementation: `lambdas/auth/guest_session.py`."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["email"],
                        "properties": {
                            "email": {"type": "string", "format": "email"},
                            "name": {"type": "string", "maxLength": 80},
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Guest session created — token set returned.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "409": {"description": "Email already has an account — log in instead."},
        },
    },

    # =========================================================================
    # PRODUCTS
    # =========================================================================
    ("GET", "/products"): {
        "summary": "List all products",
        "description": (
            "Returns every product in the catalog. Public — no auth required.\n\n"
            "Implementation: `lambdas/products/list_products.py` (full-table "
            "`scan`, normalizes legacy `image` → `images[]`)."
        ),
        "responses": {
            "200": {
                "description": "Product list.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Product"}},
                    },
                },
            },
            "500": {"$ref": "#/components/responses/ServerError"},
        },
    },
    ("GET", "/products/{id}"): {
        "summary": "Get a single product",
        "parameters": [{"$ref": "#/components/parameters/ProductIdPath"}],
        "responses": {
            "200": {
                "description": "The product.",
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/Product"},
                    },
                },
            },
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("POST", "/products"): {
        "summary": "Create a product",
        "description": "Admin only. Validation caps: name ≤200, price 0–100k, stock 0–10k, images ≤15.",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["name", "price", "description", "images"],
                        "properties": {
                            "name": {"type": "string", "maxLength": 200},
                            "price": {"type": "number", "minimum": 0, "maximum": 100000},
                            "cost": {"type": "number", "minimum": 0, "maximum": 100000},
                            "description": {"type": "string", "maxLength": 5000},
                            "category": {"type": "string", "maxLength": 60},
                            "stock": {"type": "integer", "minimum": 0, "maximum": 10000},
                            "images": {
                                "type": "array",
                                "items": {"type": "string", "format": "uri"},
                                "maxItems": 15,
                            },
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Created.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Product"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("PUT", "/products/{id}"): {
        "summary": "Update a product",
        "description": "Admin only. Partial update — same field rules as create.",
        "parameters": [{"$ref": "#/components/parameters/ProductIdPath"}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/Product"}},
            },
        },
        "responses": {
            "200": {
                "description": "Updated product.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Product"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("DELETE", "/products/{id}"): {
        "summary": "Delete a product",
        "description": "Admin only. Also removes any S3 images attached to `images[]`.",
        "parameters": [{"$ref": "#/components/parameters/ProductIdPath"}],
        "responses": {
            "200": {"description": "Deleted."},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("POST", "/products/upload-url"): {
        "summary": "Generate a presigned S3 PUT URL for a product image",
        "description": "Admin only. Returns `{uploadUrl, key}`; client `PUT`s the bytes directly to S3.",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["filename", "contentType"],
                        "properties": {
                            "filename": {"type": "string"},
                            "contentType": {"type": "string"},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Presigned URL.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "uploadUrl": {"type": "string", "format": "uri"},
                                "key": {"type": "string"},
                            },
                        },
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/products/{id}/related"): {
        "summary": "List related products",
        "description": "Public. In-memory category match against the full product scan.",
        "parameters": [{"$ref": "#/components/parameters/ProductIdPath"}],
        "responses": {
            "200": {
                "description": "Related products.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Product"}},
                    },
                },
            },
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },

    # =========================================================================
    # ORDERS
    # =========================================================================
    ("POST", "/orders"): {
        "summary": "Create an order",
        "description": (
            "Validates input server-side, recomputes totals from DynamoDB (the "
            "client's totals are ignored), starts the `OrderWorkflow` Step "
            "Function (sync execution)."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["items", "customer", "paymentMethod"],
                        "properties": {
                            "items": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 50,
                                "items": {
                                    "type": "object",
                                    "required": ["id", "quantity"],
                                    "properties": {
                                        "id": {"type": "string", "maxLength": 64},
                                        "quantity": {"type": "integer", "minimum": 1, "maximum": 100},
                                    },
                                },
                            },
                            "customer": {"$ref": "#/components/schemas/Address"},
                            "paymentMethod": {"$ref": "#/components/schemas/PaymentMethod"},
                            "paypalOrderId": {"type": "string", "maxLength": 64},
                            "couponCode": {"type": "string", "maxLength": 32},
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Order created.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string", "format": "uuid"},
                                "status": {"type": "string"},
                                "total": {"type": "number"},
                                "discount": {"type": "number"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "404": {"$ref": "#/components/responses/NotFound"},
            "409": {"$ref": "#/components/responses/Conflict"},
            "500": {"$ref": "#/components/responses/ServerError"},
        },
    },
    ("GET", "/orders"): {
        "summary": "List my orders (or all, if admin)",
        "description": (
            "Non-admins get a single-partition `query` by their `userId`. "
            "Admins get a full table scan (warning: scan-based at scale)."
        ),
        "responses": {
            "200": {
                "description": "Orders sorted by `createdAt` desc.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Order"}},
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "500": {"$ref": "#/components/responses/ServerError"},
        },
    },
    ("POST", "/orders/{orderId}/feedback"): {
        "summary": "Submit order feedback (rating + comment)",
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["rating"],
                        "properties": {
                            "rating": {"type": "integer", "minimum": 1, "maximum": 5},
                            "comment": {"type": "string", "maxLength": 1000},
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Feedback stored.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/FeedbackEntry"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("GET", "/orders/{orderId}/feedback"): {
        "summary": "Read my feedback for an order",
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "responses": {
            "200": {
                "description": "Feedback or null.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "feedback": {
                                    "anyOf": [
                                        {"$ref": "#/components/schemas/FeedbackEntry"},
                                        {"type": "null"},
                                    ],
                                },
                            },
                        },
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("PATCH", "/orders/{orderId}/note"): {
        "summary": "Set / update the customer note on an order",
        "description": "Customer-only. ≤500 chars. Sends an SES email to the admin.",
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["note"],
                        "properties": {"note": {"type": "string", "maxLength": 500}},
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Updated.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "note": {"type": "string"},
                                "updatedAt": {"type": "string", "format": "date-time"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },

    # =========================================================================
    # PAYMENTS (PayPal)
    # =========================================================================
    ("POST", "/paypal/create-order"): {
        "summary": "Create a PayPal order",
        "description": (
            "Server recomputes subtotal/discount/total from DynamoDB, writes a "
            "`pending` order, then calls PayPal `/v2/checkout/orders`."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["items", "customer"],
                        "properties": {
                            "items": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 50,
                                "items": {
                                    "type": "object",
                                    "required": ["id", "quantity"],
                                    "properties": {
                                        "id": {"type": "string"},
                                        "quantity": {"type": "integer", "minimum": 1, "maximum": 100},
                                    },
                                },
                            },
                            "customer": {"$ref": "#/components/schemas/Address"},
                            "couponCode": {"type": "string", "maxLength": 32},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "PayPal order created.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string", "format": "uuid"},
                                "paypalOrderId": {"type": "string"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
            "409": {"$ref": "#/components/responses/Conflict"},
            "502": {"$ref": "#/components/responses/BadGateway"},
        },
    },
    ("POST", "/paypal/capture-order"): {
        "summary": "Capture an approved PayPal order",
        "description": (
            "Validates ownership + PayPal-order-ID match, captures via PayPal, "
            "starts the `OrderWorkflow` Step Function on `COMPLETED`."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["orderId", "paypalOrderId"],
                        "properties": {
                            "orderId": {"type": "string", "maxLength": 64},
                            "paypalOrderId": {"type": "string", "maxLength": 64},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Capture result.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "paymentStatus": {"$ref": "#/components/schemas/PaymentStatus"},
                                "orderStatus": {"$ref": "#/components/schemas/OrderStatus"},
                                "captureStatus": {"type": "string"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
            "502": {"$ref": "#/components/responses/BadGateway"},
        },
    },
    ("POST", "/paypal/webhook"): {
        "summary": "PayPal webhook (PAYMENT.CAPTURE.* events)",
        "description": (
            "**Public route** — PayPal calls it. Verifies the signature via "
            "PayPal's `/v1/notifications/verify-webhook-signature` (strict in "
            "live, permissive in sandbox). Handles "
            "`PAYMENT.CAPTURE.COMPLETED|DENIED|REFUNDED`. Always returns 200 "
            "even on unknown events so PayPal stops retrying."
        ),
        "tags": ["Webhooks"],
        "security": [],  # public
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "event_type": {"type": "string"},
                            "resource": {"type": "object", "additionalProperties": True},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Acknowledged.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {"message": {"type": "string"}},
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },

    # =========================================================================
    # COUPONS
    # =========================================================================
    ("POST", "/coupons/validate"): {
        "summary": "Validate a coupon against a quoted subtotal",
        "description": (
            "Auth required (deliberate — keeps anonymous bots from "
            "brute-forcing the code namespace)."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["code", "subtotal"],
                        "properties": {
                            "code": {"type": "string", "maxLength": 32},
                            "subtotal": {"type": "number", "exclusiveMinimum": 0},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Discount preview.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "code": {"type": "string"},
                                "type": {"type": "string", "enum": ["percent", "fixed"]},
                                "value": {"type": "number"},
                                "discount": {"type": "number"},
                                "subtotal": {"type": "number"},
                                "newTotal": {"type": "number"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("GET", "/admin/coupons"): {
        "summary": "List all coupons (admin)",
        "responses": {
            "200": {
                "description": "Coupon list.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Coupon"}},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/coupons"): {
        "summary": "Create a coupon (admin)",
        "description": "Uses `attribute_not_exists(code)` — duplicate codes return 409.",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["code", "type", "value"],
                        "properties": {
                            "code": {"type": "string", "minLength": 3, "maxLength": 32},
                            "type": {"type": "string", "enum": ["percent", "fixed"]},
                            "value": {"type": "number", "exclusiveMinimum": 0},
                            "maxUses": {"type": "integer", "minimum": 1},
                            "expiresAt": {"type": "string", "format": "date-time"},
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Coupon created.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Coupon"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "409": {"$ref": "#/components/responses/Conflict"},
        },
    },
    ("DELETE", "/admin/coupons/{code}"): {
        "summary": "Delete a coupon (admin)",
        "parameters": [{"$ref": "#/components/parameters/CouponCodePath"}],
        "responses": {
            "200": {"description": "Deleted."},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },

    # =========================================================================
    # REVIEWS
    # =========================================================================
    ("POST", "/reviews"): {
        "summary": "Submit / update my shop review",
        "description": "One review per user. Submitting again overwrites; `createdAt` is preserved.",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["rating"],
                        "properties": {
                            "rating": {"type": "integer", "minimum": 1, "maximum": 5},
                            "comment": {"type": "string", "maxLength": 1000},
                        },
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Review stored.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/ShopReview"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("GET", "/reviews"): {
        "summary": "List shop reviews (public)",
        "responses": {
            "200": {
                "description": "Review list.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/ShopReview"}},
                    },
                },
            },
        },
    },
    ("GET", "/reviews/me"): {
        "summary": "Read my shop review (or null)",
        "responses": {
            "200": {
                "description": "Review or null.",
                "content": {
                    "application/json": {
                        "schema": {
                            "anyOf": [
                                {"$ref": "#/components/schemas/ShopReview"},
                                {"type": "null"},
                            ],
                        },
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("GET", "/admin/reviews"): {
        "summary": "List all reviews (admin)",
        "responses": {
            "200": {
                "description": "Review list.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/ShopReview"}},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("DELETE", "/admin/reviews/{userId}"): {
        "summary": "Delete a review (admin moderation)",
        "parameters": [{"$ref": "#/components/parameters/UserIdPath"}],
        "responses": {
            "200": {"description": "Deleted."},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },

    # =========================================================================
    # WISHLIST
    # =========================================================================
    ("POST", "/wishlist"): {
        "summary": "Add a product to my wishlist",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["productId"],
                        "properties": {"productId": {"type": "string"}},
                    },
                },
            },
        },
        "responses": {
            "201": {
                "description": "Added.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/WishlistEntry"}},
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("GET", "/wishlist"): {
        "summary": "List my wishlist",
        "description": "Joins on `Products` so each entry includes the full product.",
        "responses": {
            "200": {
                "description": "Wishlist with product details.",
                "content": {
                    "application/json": {
                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Product"}},
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("DELETE", "/wishlist/{productId}"): {
        "summary": "Remove a product from my wishlist",
        "parameters": [
            {
                "name": "productId",
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            },
        ],
        "responses": {
            "200": {"description": "Removed."},
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },

    # =========================================================================
    # TICKETS (customer-facing)
    # =========================================================================
    ("POST", "/tickets"): {
        "summary": "Create a new support ticket (customer)",
        "description": (
            "Creates a ticket plus the first customer message in one shot. "
            "Status starts at `open`. Body fields: `subject`, `message`, "
            "optional `category` ∈ general/payment/shipping/refund/product, "
            "optional `priority` ∈ low/med/high, optional `orderId`."
        ),
        "responses": {
            "201": {
                "description": "Created ticket with the first message.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "429": {"description": "Too many tickets — reply in an existing thread."},
        },
    },
    ("GET", "/tickets"): {
        "summary": "List my support tickets (customer)",
        "responses": {
            "200": {
                "description": "Tickets owned by the caller, newest activity first.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("GET", "/tickets/{ticketId}"): {
        "summary": "Get one of my tickets with the full thread (customer)",
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Ticket plus the messages array.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("POST", "/tickets/{ticketId}/messages"): {
        "summary": "Reply to my ticket (customer)",
        "description": (
            "Appends a message. A reply on a `waiting_customer` / resolved / "
            "closed ticket re-opens it so the admin queue surfaces it."
        ),
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Updated ticket.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "404": {"$ref": "#/components/responses/NotFound"},
            "409": {"description": "Thread is full — open a new ticket."},
        },
    },
    ("POST", "/tickets/{ticketId}/messages/upload-url"): {
        "summary": "Pre-signed S3 POST for a ticket attachment (customer)",
        "description": (
            "Keys land under `tickets/<userId>/<uuid>/...` so two users "
            "can't collide. ticketId in the path scopes the request semantically "
            "but the key prefix already enforces isolation."
        ),
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            },
        ],
        "responses": {
            "200": {
                "description": "Presigned POST.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },
    ("PATCH", "/tickets/{ticketId}"): {
        "summary": "Close or reopen my ticket (customer)",
        "description": (
            "Customers can only set status to `closed` or `open`. Anything "
            "else (priority, in_progress, etc.) is admin-only and 403's here."
        ),
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Updated ticket.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },

    # =========================================================================
    # TICKETS (admin operations)
    # =========================================================================
    ("GET", "/admin/tickets"): {
        "summary": "List all support tickets (admin)",
        "description": (
            "Full scan. Optional query params `status` and `priority` "
            "trim the payload server-side; the UI also re-filters client-side."
        ),
        "parameters": [
            {
                "name": "status",
                "in": "query",
                "required": False,
                "schema": {
                    "type": "string",
                    "enum": ["open", "in_progress", "waiting_customer", "resolved", "closed"],
                },
            },
            {
                "name": "priority",
                "in": "query",
                "required": False,
                "schema": {"type": "string", "enum": ["low", "med", "high"]},
            },
        ],
        "responses": {
            "200": {
                "description": "Tickets across all customers, newest activity first.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/tickets"): {
        "summary": "Create internal admin ticket or ticket on behalf of customer (admin)",
        "description": (
            "`ticketType: internal` → admin-only side-note ticket owned by "
            "the admin's userId, invisible to customers. "
            "`ticketType: customer_support` → ticket created on behalf of a "
            "customer (requires `onBehalfOfUserId` + `customerEmail`); the "
            "customer is notified by email."
        ),
        "responses": {
            "201": {
                "description": "Created ticket.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/tickets/{ticketId}/messages/upload-url"): {
        "summary": "Pre-signed S3 POST for an admin reply attachment (admin)",
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            },
        ],
        "responses": {
            "200": {
                "description": "Presigned POST.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/tickets/{ticketId}"): {
        "summary": "Get any ticket with the full thread (admin)",
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Ticket plus the messages array.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("POST", "/admin/tickets/{ticketId}/messages"): {
        "summary": "Reply to a customer ticket (admin)",
        "description": (
            "Default transition after reply is `waiting_customer`. Send "
            "`status` in the body to override (e.g. resolve in the same call)."
        ),
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Updated ticket.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("PATCH", "/admin/tickets/{ticketId}"): {
        "summary": "Update status / priority on a ticket (admin)",
        "description": (
            "Updates either or both of `status` and `priority`. Optional "
            "`note` is appended to `statusHistory` when status changes."
        ),
        "parameters": [
            {
                "name": "ticketId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Updated ticket.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },

    # =========================================================================
    # NEWSLETTER
    # =========================================================================
    ("POST", "/newsletter/subscribe"): {
        "summary": "Subscribe to the newsletter (public)",
        "description": (
            "Idempotent: re-subscribing returns the existing `WELCOME-XXXXXX` "
            "coupon. New subscribers get a fresh single-use coupon, 60-day expiry."
        ),
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["email"],
                        "properties": {
                            "email": {"type": "string", "format": "email", "maxLength": 200},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Re-sent existing code (idempotent), or delayed-delivery message.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {"message": {"type": "string"}, "resend": {"type": "boolean"}},
                        },
                    },
                },
            },
            "201": {
                "description": "New subscriber + new coupon.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "properties": {"message": {"type": "string"}}},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
        },
    },
    ("GET", "/newsletter/unsubscribe"): {
        "summary": "Unsubscribe (public, idempotent)",
        "parameters": [
            {"name": "email", "in": "query", "required": True, "schema": {"type": "string", "format": "email"}},
        ],
        "responses": {
            "200": {"description": "Unsubscribed (or already was)."},
        },
    },

    # =========================================================================
    # PUBLIC
    # =========================================================================
    ("GET", "/recent-sales"): {
        "summary": "Anonymized recent paid orders (social-proof widget)",
        "description": (
            "Public. Anonymizes to first name + first letter of city. ≤7d window, "
            "top 20."
        ),
        "responses": {
            "200": {
                "description": "Social-proof entries.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "city": {"type": "string"},
                                    "product": {"type": "string"},
                                    "createdAt": {"type": "string", "format": "date-time"},
                                },
                            },
                        },
                    },
                },
            },
            "500": {"$ref": "#/components/responses/ServerError"},
        },
    },

    # =========================================================================
    # ACCOUNT
    # =========================================================================
    ("GET", "/account/export"): {
        "summary": "GDPR Art. 15 data export",
        "description": "Returns identity + orders + feedback + reviews + wishlist as one JSON blob.",
        "responses": {
            "200": {
                "description": "Full export.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "exportedAt": {"type": "string", "format": "date-time"},
                                "identity": {"type": "object"},
                                "orders": {"type": "array"},
                                "orderFeedback": {"type": "array"},
                                "shopReview": {"type": "object", "nullable": True},
                                "wishlist": {"type": "array"},
                            },
                        },
                    },
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
        },
    },

    # =========================================================================
    # ADMIN — orders
    # =========================================================================
    ("PATCH", "/admin/orders/{orderId}/status"): {
        "summary": "Update order status (admin)",
        "description": (
            "Allowed: `pending|paid|shipped|delivered|returned|cancelled`. "
            "On `shipped` sends customer mail with PDF invoice attached "
            "(falls back to HTML-only if PDF build fails). Audits via "
            "`shared.audit.log`."
        ),
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["status"],
                        "properties": {
                            "status": {"$ref": "#/components/schemas/OrderStatus"},
                            "trackingNumber": {"type": "string", "maxLength": 80},
                            "carrier": {"type": "string", "maxLength": 40},
                            "note": {"type": "string", "maxLength": 500},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Status updated.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "status": {"$ref": "#/components/schemas/OrderStatus"},
                                "mailSent": {"type": "boolean"},
                                "mailError": {"type": "string", "nullable": True},
                                "updatedAt": {"type": "string", "format": "date-time"},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("POST", "/admin/orders/{orderId}/refund"): {
        "summary": "Refund an order (admin)",
        "description": (
            "Full or partial. PayPal orders call PayPal `/v2/payments/captures/"
            "{captureId}/refund`. Bank-transfer orders are marked refunded "
            "without money movement (manual bank op)."
        ),
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "requestBody": {
            "required": False,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "amount": {"type": "number", "exclusiveMinimum": 0},
                            "note": {"type": "string", "maxLength": 500},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Refunded.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "refunded": {"type": "boolean"},
                                "amount": {"type": "number"},
                                "method": {"type": "string"},
                                "mailSent": {"type": "boolean"},
                                "paypalRefundId": {"type": "string", "nullable": True},
                            },
                        },
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
            "502": {"$ref": "#/components/responses/BadGateway"},
        },
    },
    ("GET", "/admin/orders/export"): {
        "summary": "Export orders as CSV (admin)",
        "responses": {
            "200": {
                "description": "CSV file.",
                "content": {"text/csv": {"schema": {"type": "string"}}},
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/orders/{orderId}/feedback"): {
        "summary": "List all feedback entries for an order (admin)",
        "parameters": [{"$ref": "#/components/parameters/OrderIdPath"}],
        "responses": {
            "200": {
                "description": "Feedback entries.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "orderId": {"type": "string"},
                                "feedback": {
                                    "type": "array",
                                    "items": {"$ref": "#/components/schemas/FeedbackEntry"},
                                },
                            },
                        },
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },

    # =========================================================================
    # ADMIN — insights, goals, ad-spend
    # =========================================================================
    ("GET", "/admin/sales-dashboard"): {
        "summary": "Founder sales dashboard (admin)",
        "description": (
            "Single Lambda computing revenue/profit/AOV/ROAS/goal-progress/"
            "top-products/dead-stock/return-rate. Scan-based — replace with a "
            "precomputed summary table once orders > ~50k."
        ),
        "responses": {
            "200": {
                "description": "Dashboard metrics.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/todos"): {
        "summary": "List the caller's personal todo items (admin)",
        "description": (
            "Returns all items owned by the calling admin (`userId = sub`), "
            "newest first. Used by the admin todo/reminder/goals page."
        ),
        "responses": {
            "200": {
                "description": "Items list.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/todos"): {
        "summary": "Create a personal todo / reminder / goal / note (admin)",
        "responses": {
            "201": {
                "description": "Created item.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("PATCH", "/admin/todos/{itemId}"): {
        "summary": "Partial update of a todo item (admin)",
        "description": (
            "Only the fields present in the body are updated. Useful for "
            "single-field changes like `{status: \"done\"}` or appending images."
        ),
        "parameters": [
            {
                "name": "itemId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {
                "description": "Updated item.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
            "404": {"$ref": "#/components/responses/NotFound"},
        },
    },
    ("DELETE", "/admin/todos/{itemId}"): {
        "summary": "Delete a todo item (admin)",
        "description": (
            "Deletes the row in DynamoDB. Associated S3 images are NOT "
            "deleted (storage cost is negligible; manual sweep if needed)."
        ),
        "parameters": [
            {
                "name": "itemId",
                "in": "path",
                "required": True,
                "schema": {"type": "string", "format": "uuid"},
            },
        ],
        "responses": {
            "200": {"description": "Deleted."},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/todos/upload-url"): {
        "summary": "Pre-signed S3 POST for a todo image attachment (admin)",
        "description": (
            "Same pattern as `/products/upload-url` but keys are written "
            "under `todos/<userId>/<uuid>/...` so personal notes don't mix "
            "with the public product gallery."
        ),
        "responses": {
            "200": {
                "description": "Presigned POST.",
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/inventory-dashboard"): {
        "summary": "Inventory analytics dashboard (admin)",
        "description": (
            "Per-product inventory table plus restock + sale recommendations. "
            "Aggregates Orders × Products in a single Lambda. Pass "
            "`?format=csv` for a downloadable CSV of the per-product table."
        ),
        "parameters": [
            {
                "name": "format",
                "in": "query",
                "required": False,
                "schema": {"type": "string", "enum": ["json", "csv"]},
                "description": "Set to `csv` to download the per-product table as CSV.",
            },
        ],
        "responses": {
            "200": {
                "description": (
                    "Inventory metrics (JSON) or CSV (when `format=csv`)."
                ),
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "additionalProperties": True},
                    },
                    "text/csv": {"schema": {"type": "string"}},
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/ad-spend"): {
        "summary": "List ad-spend rows (admin)",
        "responses": {
            "200": {
                "description": "Ad-spend list.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "items": {
                                    "type": "array",
                                    "items": {"$ref": "#/components/schemas/AdSpendRow"},
                                },
                            },
                        },
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/ad-spend"): {
        "summary": "Upsert ad spend (admin)",
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/AdSpendRow"},
                },
            },
        },
        "responses": {
            "201": {
                "description": "Upserted.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/AdSpendRow"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("DELETE", "/admin/ad-spend/{date}/{channel}"): {
        "summary": "Delete an ad-spend row (admin)",
        "parameters": [
            {"$ref": "#/components/parameters/DateChannelDatePath"},
            {"$ref": "#/components/parameters/DateChannelChannelPath"},
        ],
        "responses": {
            "200": {"description": "Deleted."},
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("GET", "/admin/goal/{month}"): {
        "summary": "Read monthly profit goal (admin)",
        "parameters": [{"$ref": "#/components/parameters/MonthPath"}],
        "responses": {
            "200": {
                "description": "Goal (or 0 if unset).",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Goal"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("PUT", "/admin/goal/{month}"): {
        "summary": "Set monthly profit goal (admin)",
        "parameters": [{"$ref": "#/components/parameters/MonthPath"}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["profitGoal"],
                        "properties": {
                            "profitGoal": {"type": "number", "minimum": 0, "maximum": 100000},
                        },
                    },
                },
            },
        },
        "responses": {
            "200": {
                "description": "Goal saved.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Goal"}},
                },
            },
            "400": {"$ref": "#/components/responses/BadRequest"},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },

    # =========================================================================
    # ADMIN — audit + seed
    # =========================================================================
    ("GET", "/admin/audit"): {
        "summary": "List the admin audit log (admin)",
        "responses": {
            "200": {
                "description": "Audit entries.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/AuditEntry"},
                        },
                    },
                },
            },
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
    ("POST", "/admin/seed-products"): {
        "summary": "Seed default products (admin, dev/bootstrap)",
        "responses": {
            "200": {"description": "Seed complete."},
            "403": {"$ref": "#/components/responses/Forbidden"},
        },
    },
}
