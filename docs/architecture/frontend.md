# Frontend Architecture

Angular 17 SPA, classic NgModule app (not standalone). Compiled to S3 + served via CloudFront.

## Module / routing

- Single `AppModule` (`frontend/src/app/app.module.ts`) declares all features (no lazy loading).
- Routes in `frontend/src/app/app-routing.module.ts`:

| Path                       | Component                | Guard           |
| -------------------------- | ------------------------ | --------------- |
| `/products`, `/products/:id` | `ProductListComponent`, `ProductDetailComponent` | none |
| `/cart`                    | `CartComponent`          | none            |
| `/checkout`                | `CheckoutComponent`      | `AuthGuard`     |
| `/orders`                  | `MyOrdersComponent`      | `AuthGuard`     |
| `/wishlist`                | `WishlistComponent`      | `AuthGuard`     |
| `/konto`                   | `AccountComponent`       | `AuthGuard`     |
| `/admin`, `/admin/dashboard` | `AdminComponent`, `DashboardComponent` | `AdminGuard` |
| `/auth`                    | `AuthComponent`          | none            |
| `/legal`, `/impressum`, `/datenschutz`, `/agb`, `/versand`, `/faq` | `LegalComponent` | none |
| `**`                       | redirect → `/products`   |                 |

Guards: `auth.guard.ts` (logged in), `admin.guard.ts` (logged in AND group=admin).

## State management

No NgRx / signals. Stateful concerns live in `@Injectable({providedIn:'root'})` services:

| Service                   | Responsibility                                                |
| ------------------------- | ------------------------------------------------------------- |
| `AuthService`             | Cognito SRP login, token refresh, idle-logout, group caching  |
| `CartService`             | Cart items persisted in localStorage (key in `state/cart/`)   |
| `ProductService`          | REST CRUD against `/products`                                 |
| `OrderService`            | Create + list + feedback + admin status                       |
| `PaypalService`           | `/paypal/create-order`, `/paypal/capture-order`               |
| `CouponService`           | Validate code at checkout                                     |
| `WishlistService`         | Persistent per-user wishlist                                  |
| `ReviewService`           | Shop-wide reviews (one per user)                              |
| `RecentlyViewedService`   | localStorage-only "last seen" list                            |
| `ThemeService`            | Dark/light persisted in localStorage                          |
| `SeoService`              | Updates `<title>` / meta tags per route                       |
| `AdminToolsService`       | Seed products, list audit, sales-dashboard, refunds           |

## API integration pattern

- Base URL from `environment.apiUrl` (injected at build time, see [environments.md](../conventions/environments.md)).
- All HTTP goes through `HttpClient` + `AuthInterceptor` (`core/interceptors/auth.interceptor.ts`).
  - Interceptor only attaches `Authorization: Bearer <idToken>` when the request URL starts with `environment.apiUrl` (prevents leaking the token to e.g. PayPal SDK CDN).
  - Token source: `AuthService.idToken` (Cognito ID token, not access token — backend reads `email`, `name`, `cognito:groups` claims).

## Authentication flow (frontend side)

- `AuthService` wraps `amazon-cognito-identity-js`.
- Custom storage adapter (`SwitchableCognitoStorage`) routes Cognito SDK persistence to:
  - `localStorage` when "remember me" is ON (survives browser restart, capped at 1 day by refresh-token TTL).
  - `sessionStorage` when OFF (wiped on tab close).
- `restoreSession()` runs on app boot; `refreshSession()` is callable on demand.
- Idle timer auto-logs out after **30 minutes** of no `mousemove`/`keydown`/`touchstart`/`click` (runs outside Angular zone to avoid CD churn).

## Component organization

```
features/
  account/              ← /konto — profile, GDPR export
  admin/                ← /admin — single big tab (orders, products, coupons, reviews, ads, goals)
  admin (dashboard)/    ← /admin/dashboard — sales metrics
  auth/                 ← /auth — sign in/up/confirm/forgot
  cart/                 ← /cart
  checkout/             ← /checkout
  cookie-banner/
  language-switcher/
  legal/                ← multi-page Impressum/Datenschutz/AGB/Versand/FAQ
  newsletter/
  orders/               ← /orders — customer order history
  products/             ← /products, /products/:id
  recently-viewed/      ← homepage widget
  reviews/              ← embeddable list + submit
  social-proof/         ← "Anna aus B. hat ... gekauft" widget
  trust-badges/
  wishlist/             ← /wishlist
```

Each feature is a flat folder with `<feature>.component.{ts,html,scss}` — there are **no** sub-component folders for now. Watch for component bloat (`admin.component.ts` is the most likely violator).

## Environment handling

Three TS files:

- `environment.ts` — local dev defaults (localhost API, Cognito placeholders).
- `environment.dev.ts` — generated by `deploy-dev.yml` from CloudFormation outputs.
- `environment.prod.ts` — generated by `deploy-prod.yml`.

The deploy workflow rewrites the file with `sed` after `aws cloudformation describe-stacks`. Never commit non-placeholder values to `environment.prod.ts`.

## Build / deploy flow

```mermaid
flowchart LR
  PR[PR opened] --> DEV[deploy-dev.yml]
  DEV -->|sam deploy| BE[Backend → yazan-shop-dev]
  DEV -->|inject env + ng build| FE[Frontend → S3]
  FE --> CFI[CloudFront invalidate /*]

  MAIN[merge to main] --> PROD[deploy-prod.yml]
  PROD --> TESTS[pytest tests/]
  TESTS --> BEP[Backend → yazan-shop-prod]
  BEP --> FEP[Frontend → S3 prod bucket]
  FEP --> CFIP[CloudFront invalidate /*]
```

- S3 sync uses `--cache-control public,max-age=31536000,immutable` for hashed assets; `index.html` uploaded with `no-cache, no-store, must-revalidate`.
- CloudFront 403/404 → `/index.html` with status 200 (SPA fallback).

## Frontend cross-cutting concerns

- **i18n** — `language-switcher` feature; copy is in German with English fallbacks. No formal i18n framework in use yet.
- **SEO** — `SeoService` updates `<title>` and meta; no SSR (CloudFront serves static `index.html`).
- **Analytics** — none wired in yet.
- **Cookie consent** — `cookie-banner` feature; storage decision drives whether to enable analytics in the future.
