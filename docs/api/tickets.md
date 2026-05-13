# Tickets / Support API

Customer-facing ticketing + admin operations dashboard. Backed by a single Lambda (`lambdas/tickets/tickets.py`) and one DynamoDB table (`TicketsTable`).

## Data model

`TicketsTable`:

| Key                | Type          | Notes                                              |
|--------------------|---------------|----------------------------------------------------|
| `userId` (HASH)    | string        | Customer's Cognito sub. Owner of the ticket.       |
| `ticketId` (RANGE) | string (uuid) | Per-customer thread id.                            |

GSI **`ticketId-index`** — HASH on `ticketId`, ProjectionType=ALL — so admins can resolve any ticketId without scanning all users.

Each item carries the full thread inline:

```json
{
  "userId": "...",
  "ticketId": "...",
  "subject": "...",
  "category": "general|payment|shipping|refund|product",
  "status":   "open|in_progress|waiting_customer|resolved|closed",
  "priority": "low|med|high",
  "orderId":  "<optional>",
  "customerEmail": "...",
  "messages": [
    { "messageId": "...", "role": "customer|admin", "authorEmail": "...", "body": "...", "createdAt": "..." }
  ],
  "statusHistory": [
    { "status": "...", "byRole": "customer|admin|system", "byEmail": "...", "note": "...", "timestamp": "..." }
  ],
  "createdAt": "...",
  "updatedAt": "...",
  "lastMessageAt": "...",
  "lastMessageBy": "customer|admin"
}
```

Inline messages let the whole ticket be read with a single `get_item`. Caps: 50 tickets/customer, 200 messages/thread — beyond that the API returns 429 / 409 and prompts the user to open a new ticket. Same pattern that `Orders` uses for `statusHistory[]` and `list_append`.

## Customer routes

All require a Cognito JWT. Per-ticket ownership is enforced by the `Key` including `userId = sub`.

### `POST /tickets`

Create a ticket plus its first message. Body:

```json
{
  "subject":  "...",
  "message":  "...",
  "category": "general",
  "priority": "med",
  "orderId":  "optional"
}
```

Status starts at `open`.

### `GET /tickets`

List my tickets, sorted by `lastMessageAt` desc (chat-inbox style).

### `GET /tickets/{ticketId}`

One of my tickets with the full thread.

### `POST /tickets/{ticketId}/messages`

Append a reply. A reply to a `waiting_customer` ticket auto-transitions back to `open` so the admin queue surfaces it.

## Admin routes

All require the Cognito `admin` group.

### `GET /admin/tickets[?status=&priority=]`

Full scan across customers. Server-side filters trim payload size; the UI also re-filters client-side. Sorted by `lastMessageAt` desc.

### `GET /admin/tickets/{ticketId}`

Resolve any ticket via the `ticketId-index` GSI, then re-read from the base table for a consistent view of `messages[]`.

### `POST /admin/tickets/{ticketId}/messages`

Admin reply. **Default transition after reply is `waiting_customer`** — pass `status` in the body to override (e.g. `{ "message": "...", "status": "resolved" }` resolves in one call).

### `PATCH /admin/tickets/{ticketId}`

Update `status` and/or `priority`. Optional `note` is appended to `statusHistory` whenever status changes.

## Frontend

- Customer page: `/support` → [`features/support/support.component.ts`](../../frontend/src/app/features/support/support.component.ts). Inbox layout with the user's tickets on the left and the active thread on the right.
- Admin page: `/admin/tickets` → [`features/admin-tickets/admin-tickets.component.ts`](../../frontend/src/app/features/admin-tickets/admin-tickets.component.ts). Status-tabbed inbox, inline status + priority picker, status-on-reply selector, status-history accordion.

## Not implemented (intentionally)

- **Email notifications** on new messages — admin currently sees them by visiting `/admin/tickets`. Tie into `shared/mail.py` when we want push.
- **Attachments** — `body` is text-only. Reuse the products / todos pre-signed POST pattern when needed.
- **Per-admin assignment** — there is one admin, so no assignee field. Add when there are multiple agents.
- **Audit log** — admin mutations on tickets are not written to `AuditLogTable`. Hook in `shared/audit.py` if we ever need a separate trail beyond `statusHistory[]`.
