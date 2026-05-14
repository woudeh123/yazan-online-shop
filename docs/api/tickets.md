# Tickets / Support API

Customer support tickets + internal admin tickets. Single Lambda
(`lambdas/tickets/tickets.py`) dispatches all routes; one DynamoDB table
(`TicketsTable`) backs both ticket types.

## Data model

`TicketsTable`:

| Key                | Type          | Notes                                              |
|--------------------|---------------|----------------------------------------------------|
| `userId` (HASH)    | string        | Ticket owner — customer's Cognito sub for customer tickets, admin's sub for internal tickets. |
| `ticketId` (RANGE) | string (uuid) | Per-owner thread id.                               |

GSI **`ticketId-index`** — HASH on `ticketId`, ProjectionType=ALL — so admins resolve any ticketId without scanning all users.

Item shape:

```json
{
  "userId": "...",
  "ticketId": "...",
  "ticketType":    "customer_support" | "internal",
  "createdByRole": "customer" | "admin",
  "subject": "...",
  "category": "general|payment|shipping|refund|product",
  "status":   "open|in_progress|waiting_customer|resolved|closed",
  "priority": "low|med|high|urgent",
  "orderId":  "<optional>",
  "customerEmail": "...",
  "messages": [
    {
      "messageId": "...",
      "role":      "customer|admin|system",
      "authorEmail": "...",
      "body":      "...",
      "attachments": ["https://..."],
      "createdAt": "..."
    }
  ],
  "statusHistory": [
    { "status": "...", "byRole": "customer|admin|system", "byEmail": "...", "note": "...", "timestamp": "..." }
  ],
  "createdAt": "...",
  "updatedAt": "...",
  "lastMessageAt": "...",
  "lastMessageBy": "customer|admin|system"
}
```

### Key concepts

- **`ticketType`**:
  - `customer_support` — customer-facing. Visible to the customer on `/support`. Admin sees in the **Kunden-Support** tab.
  - `internal` — admin scratchpad / handover note. Owner is the admin's userId so it never surfaces in any customer query. Admin sees in the **Intern** tab.
- **System messages**: every status transition appends a `role: "system"` entry to `messages[]` (in addition to the canonical row in `statusHistory[]`). The chat UI renders these as centered "Status: …" pills. The history list is still the authoritative log for audits.
- **`urgent`** priority is reserved for life-or-death (paid order is not arriving, mass refund needed). UI renders it solid red.
- **Inline messages, inline history** — no separate `TicketMessages` / `Attachments` / `TicketStatusHistory` tables. Limits: 50 tickets per customer, 200 messages per thread. We outgrow this when admin volume gets serious — until then, single `get_item` reads.

## Role separation

The two portals never overlap — a clean split between *asking for support* and *managing support*:

| | Customer (non-admin) | Admin |
|---|---|---|
| Frontend page | `/support` (`SupportComponent`) | `/admin/tickets` (`AdminTicketsComponent`) |
| Frontend route guard | `CustomerGuard` — logged-in **and not admin**; admins are redirected to `/admin/tickets` | `AdminGuard` |
| Nav link visibility | "Support" — `*ngIf="isLoggedIn && !isAdmin"` | "Tickets (Admin)" — `*ngIf="isAdmin"` |
| Backend routes | `*/tickets/*` — **rejects admins with 403** | `*/admin/tickets/*` — requires `admin` group |

An admin therefore cannot open a ticket "against himself": the customer routes 403 for admins at the API edge, the SPA hides the link, and the route guard bounces a hand-typed `/support` URL. Admins create tickets only via `POST /admin/tickets` (internal notes, or on-behalf-of a customer).

> **Scaling to support agents/moderators later:** add a `support_agent` Cognito group, widen `AdminGuard` / `is_admin()` to accept it (or add an `is_support_staff()` helper), and the same route map applies — no structural change.

## Customer routes

All require a Cognito JWT **and a non-admin caller** (admins get 403 — see Role separation above). Per-ticket ownership is enforced by the `Key` always including `userId = sub`.

### `POST /tickets`
Create a customer-support ticket plus its first message.

```json
{
  "subject":     "...",
  "message":     "...",
  "category":    "general",
  "priority":    "med",
  "orderId":     "optional",
  "attachments": ["https://<images-bucket>.s3.<region>.amazonaws.com/tickets/..."]
}
```

Status starts at `open`. Admin gets an SES notification mail.

### `GET /tickets`
List my tickets (newest activity first). `ticketType: internal` is filtered out — those belong to admins.

### `GET /tickets/{ticketId}`
One of my tickets with the full thread.

### `POST /tickets/{ticketId}/messages`
Append a reply. Body: `{ message, attachments? }`. A reply on a `waiting_customer` / `resolved` / `closed` ticket re-opens it.

### `POST /tickets/{ticketId}/messages/upload-url`
Pre-signed S3 POST for an image attachment. Keys land under `tickets/<userId>/<uuid>/<filename>`. Validated content types: jpeg/png/webp/gif, max 10 MB.

### `PATCH /tickets/{ticketId}`
Close / reopen my own ticket. Body: `{ status: "closed" | "open" }`. Customers cannot set any other status (admin-only).

## Admin routes

All require the Cognito `admin` group.

### `GET /admin/tickets[?status=&priority=&type=]`
Full scan across owners. Query params trim payload server-side; UI also re-filters client-side. `type=internal` or `type=customer_support` is the most common filter and matches the top-level tabs on the operations dashboard.

### `POST /admin/tickets`
Create either:
- **Internal ticket** (`ticketType: internal`) — owned by the admin, invisible to customers. Useful for "follow up with supplier", "investigate refund delay" etc.
- **On-behalf-of customer ticket** (`ticketType: customer_support`) — admin opens a ticket for a customer who reached out via phone/social. Requires `onBehalfOfUserId` (their Cognito sub) and `customerEmail`. The customer is notified by email.

### `GET /admin/tickets/{ticketId}`
Resolve any ticket via `ticketId-index`, then re-read from base table for consistent `messages[]`.

### `POST /admin/tickets/{ticketId}/messages`
Admin reply. Body: `{ message, attachments?, status? }`.
- For customer-support tickets, default transition after reply is **`waiting_customer`**.
- For internal tickets, status stays as-is unless `status` is explicit.
- Customer gets an SES "Antwort" mail on customer-support replies; internal tickets never email anyone.

### `POST /admin/tickets/{ticketId}/messages/upload-url`
Pre-signed S3 POST for an admin attachment. Same constraints as the customer endpoint.

### `PATCH /admin/tickets/{ticketId}`
Update `status` and/or `priority`. Customer-support tickets trigger an SES status mail to the customer; internal tickets stay silent. Status changes always append both a `statusHistory[]` entry and a system message to `messages[]`.

## Email notifications (via SES)

Best-effort — failures log and continue, never block the API:

| Event                                          | To             | Sent? |
|------------------------------------------------|----------------|-------|
| Customer creates `customer_support` ticket     | `SELLER_EMAIL` | always |
| Admin replies to `customer_support` ticket     | customer       | when admin reply has a body |
| Admin changes status on `customer_support` ticket | customer    | when status actually changes |
| Admin creates `customer_support` on-behalf-of  | customer       | always |
| Anything on `internal` tickets                 | nobody         | never |

## Frontend

- **Customer page** `/support` → [`features/support/support.component.ts`](../../frontend/src/app/features/support/support.component.ts) — guarded by `CustomerGuard` (logged-in non-admins only).
  - Inbox-style layout, customer left / admin right, system events centered.
  - Composer modal with required-field validation, image attachments, category, priority (incl. `urgent`).
  - Close / Reopen via confirmation modal.
  - Toast notifications, loading skeleton, empty state, polling refresh every 25 s.

- **Admin operations dashboard** `/admin/tickets` → [`features/admin-tickets/admin-tickets.component.ts`](../../frontend/src/app/features/admin-tickets/admin-tickets.component.ts)
  - Top-level **Kunden-Support / Intern** tabs separate the two ticket types.
  - Status sub-tabs (Offen / In Bearbeitung / Wartet auf Kunden / Gelöst / Geschlossen) plus search across ID / subject / email / order.
  - Sort: zuletzt aktualisiert, älteste, Priorität, neueste zuerst.
  - Chat thread with same bubble layout as the customer page; system events centered.
  - Inline status + priority pickers; destructive transitions (close/resolve/reopen) trigger a confirmation modal.
  - Internal-ticket composer modal (admin creates new tickets directly from the dashboard).
  - Reply composer with attachments + "Status nach Antwort"-Dropdown (resolve in one call).
  - Unread indicator (red dot + bold subject) for customer-last-replied tickets.
  - Polling refresh every 20 s while page is open; toast notifications for send / status changes.

## Security

- All routes behind the Cognito JWT authoriser (no public ticketing — spam control out of scope).
- **Role separation enforced on three layers** (defence-in-depth): nav-link `*ngIf`, route guards (`CustomerGuard` / `AdminGuard`), and the Lambda dispatcher. Customer `*/tickets/*` routes 403 for admins; admin `*/admin/tickets/*` routes 403 for non-admins. A hand-crafted request can't bypass the SPA.
- Customer routes always pin `userId = sub` in the `Key`, so a customer cannot read or write another customer's ticket.
- Admin routes check the `admin` Cognito group before executing.
- Attachment URLs are validated server-side: they must point at our own image bucket, otherwise the API rejects with 400. Stops an attacker from getting the UI to render arbitrary remote assets.
- File uploads are limited by content-type whitelist (image only) and `content-length-range` (≤ 10 MB) baked into the presigned POST.
- Internal tickets are owned by the admin's userId — a leaked admin-side request to `GET /tickets` would surface no internal data.

## Not implemented (intentionally — sole-dev, single-admin shop)

- **WebSocket real-time** — polling every 20–25 s is indistinguishable from "live" for one admin and adds zero infra cost. Switch when admin headcount > 1.
- **Separate participants table** — there is at most one customer + one admin per thread; modelling participants would be dead weight.
- **Message read receipts** — admin's "unread" badge is derived from `lastMessageBy === 'customer'`. A per-message read timestamp is in-scope when we add multi-agent.
- **Audit log** — admin mutations are not duplicated into `AuditLogTable`; `statusHistory[]` is the source of truth. Hook into `shared/audit.py` if a separate trail becomes a compliance ask.
