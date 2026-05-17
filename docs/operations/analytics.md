# Analytics (Google Analytics 4)

This page is the day-to-day "how does the shop track visitors" reference.
For the bigger picture and where new providers should plug in, see the
"Adding a future provider" section at the bottom.

## Architecture in one picture

```
┌───────────────────┐     ┌────────────────────┐     ┌────────────────┐
│  CookieBanner UI  │ ──► │  ConsentService    │ ──► │ AnalyticsSvc   │
│  (Accept all /    │     │  (BehaviorSubject) │     │ (loads gtag,   │
│   Only essential) │     │  localStorage      │     │  fires events) │
└───────────────────┘     └────────────────────┘     └────────────────┘
                                    │                         │
                                    │                         ▼
                                    │                ┌────────────────┐
                                    │                │  Google GA4    │
                                    └─ analytics$ ──►│  (Measurement  │
                                                     │   ID env var)  │
                                                     └────────────────┘
```

Three rules — break them and the privacy/maintenance story falls apart:

1. **No component calls `gtag(...)`.** Components call methods on
   `AnalyticsService` only.
2. **Nothing loads until consent is granted.** `AnalyticsService`
   subscribes to `ConsentService.analytics$` and only injects
   `gtag.js` after the user accepts all cookies.
3. **No GA4 Measurement ID → fully inert.** Local dev and any preview
   build runs without analytics; the service short-circuits in its
   constructor and never touches the DOM.

## Consent flow

1. First visit → cookie banner renders (`features/cookie-banner`).
2. User clicks **"Akzeptieren"** → `ConsentService.acceptAll()` writes
   `{decidedAt, acceptedAll: true}` to `localStorage` and emits on
   `analytics$`.
3. `AnalyticsService` sees `analytics$ === true` → injects gtag.js,
   sends GA4 `consent: analytics_storage=granted`.
4. User clicks **"Nur notwendige"** → `acceptedAll: false`, gtag.js is
   never loaded.
5. User revokes via the legal page → `ConsentService.reset()` clears
   the record; banner reappears; gtag (if already loaded) gets
   `consent: analytics_storage=denied`.

Storage key: `cookie.consent` (same key the old banner already used,
so existing visitors don't re-see the banner after this PR lands).

## Tracked events

All emitted via `gtag('event', <name>, …)` using GA4 enhanced-ecommerce
parameter names so the data lands in GA4's built-in reports without
custom configuration.

| When | Method | Where |
| --- | --- | --- |
| Any SPA route change | `trackPageView(url)` | `app.component.ts` (Router `NavigationEnd`) |
| Product detail page mount | `trackProductView(item)` | `product-detail.component.ts` after successful load |
| Add-to-cart from list / detail / wishlist | `trackAddToCart(item)` | `product-list`, `product-detail`, `wishlist` |
| Checkout page mounts with items | `trackBeginCheckout(items, value)` | `checkout.component.ts#ngOnInit` |
| PayPal capture succeeds | `trackPurchase(orderId, value, items)` | `checkout.component.ts#onApprove` |
| Bank-transfer order placed | `trackPurchase(orderId, value, items)` | `checkout.component.ts#placeBankOrder` |

`AnalyticsItem` shape used everywhere:

```ts
{ id: string; name: string; price: number; quantity?: number; category?: string }
```

## Turning it on

1. GA4 dashboard → Admin → Data Streams → Web → copy the
   **Measurement ID** (format: `G-XXXXXXXXXX`).
2. GitHub repo → Settings → Secrets and variables → Actions → Secrets:
   - `GA4_MEASUREMENT_ID_DEV` — for dev (uses the dev GA4 property).
   - `GA4_MEASUREMENT_ID_PROD` — for prod.
3. Push a commit or rerun the deploy workflow. The CI step that
   generates `environment.dev.ts` / `environment.prod.ts` now injects
   the ID. Empty secret → empty field → service stays inert.

Smoke test after deploy:

- Open the shop in an incognito window.
- Accept cookies on the banner.
- Open DevTools → Network → filter `googletagmanager`. The
  `gtag/js?id=G-…` request should appear after the click.
- GA4 dashboard → "Realtime" tab → you should appear within 30 s.

## Adding a future provider (Meta Pixel, TikTok Pixel, …)

The architecture deliberately has **one consent source + one tracking
facade**. To add Meta:

1. Create `meta.service.ts` next to `analytics.service.ts`. Same
   constructor pattern: inject `ConsentService`, subscribe to
   `analytics$`, dynamically inject the Meta Pixel script on `true`.
2. Add methods with the **same signatures** as `AnalyticsService`
   (`trackPageView`, `trackProductView`, …). Call sites stay unchanged
   if you let both services self-register from the constructor.
3. Add `metaPixelId` to all three `environment.*.ts` files and the CI
   sed-injection blocks.
4. Update the cookie-banner copy ("we use Google Analytics and Meta
   Pixel for…") and this doc.

The same recipe works for Microsoft Clarity, TikTok, Pinterest, etc.
None of these touch the call sites in `product-detail` / `checkout` /
`product-list` / `wishlist`.

## Why GDPR people will be happy

- No GA4 cookies are written until the user explicitly clicks "Accept all".
- `anonymize_ip: true` is set on the GA4 config call (IP-truncation in
  the EU region).
- Ad-related consent flags (`ad_storage`, `ad_user_data`,
  `ad_personalization`) are **always denied** until you add a separate
  marketing-only category — keeps the door open for a granular
  consent UI later.
- Consent withdrawal works mid-session via `gtag('consent', 'update', …)`.

## Why this design over alternatives

- **Single service, hand-rolled gtag wrapper** vs. an npm package
  (`@analytics/google-analytics` etc.): the wrapper is ~150 lines and
  has zero runtime deps. The npm packages drag in their own
  consent/queueing layer that we'd have to re-wrap to enforce
  consent-first loading anyway.
- **gtag.js loaded only after consent** vs. loaded upfront with
  `consent: denied`: the latter is allowed by Google but still pings
  `googletagmanager.com` and shows up as a network call before
  consent. We avoid the optics.
