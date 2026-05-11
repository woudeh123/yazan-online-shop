# Tickets / Support API

**Not implemented.**

No support / ticket system exists in this codebase:

- No `lambdas/tickets/`.
- No `SupportTickets` DynamoDB table.
- No frontend `features/support/` or `features/tickets/`.

Customer-facing communication channels in the current product:

- **Order note** (`PATCH /orders/{id}/note`) — free-form per-order note from customer, mailed to admin.
- **Order feedback** (`POST /orders/{id}/feedback`) — rating + comment post-delivery.
- **Shop review** (`POST /reviews`) — public shop-wide testimonial.

Inbound contact otherwise happens via the email address surfaced in `/impressum` (out of band).

If you build a ticketing system, the closest existing patterns to follow are:

- DynamoDB schema like `Orders` (PK = `userId`, SK = `ticketId`, GSI on `ticketId`).
- Status lifecycle with `statusHistory[]` appended via `list_append` (same as orders).
- Customer + admin mail templates in `shared/mail.py`.
- Audit log on admin-side mutations.
