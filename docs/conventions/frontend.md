# Frontend Conventions

Angular 17 + TypeScript + SCSS, classic NgModule (not standalone). Conventions are codified by example in `frontend/src/app/`.

## Folder structure

```
frontend/src/app/
├── app.module.ts            ← declares every feature component
├── app-routing.module.ts
├── auth.guard.ts
├── admin.guard.ts
├── core/
│   ├── core.module.ts
│   ├── interceptors/auth.interceptor.ts
│   └── services/             ← @Injectable({providedIn:'root'}) only
├── features/<name>/
│   ├── <name>.component.ts
│   ├── <name>.component.html
│   └── <name>.component.scss
├── shared/                   ← reusable presentational components (small)
└── state/cart/               ← cart-specific storage helpers
```

## Routing

- Declared in `app-routing.module.ts`. Single flat `Routes` array.
- Guards: `AuthGuard` (logged in), `AdminGuard` (logged in + group=admin).
- All unknown paths redirect to `/products`.
- No lazy loading today. When adding it, start with `/admin` and `/admin/dashboard`.

## Services

- All app-wide singletons live in `core/services/`.
- Each is `@Injectable({providedIn: 'root'})` — no `NgModule.providers` entries needed.
- Public surface keeps `Observable<T>` return types; internal state uses `BehaviorSubject`.
- Naming: `<Domain>Service` class in `<domain>.service.ts`.

## Components

- Smart components live under `features/<name>/`. No subcomponent folders today.
- Each component has all three files (`.ts`, `.html`, `.scss`). Inline templates are discouraged.
- `templateUrl` and `styleUrls` use relative paths.
- Components inject services via constructor.

## Auth

- **Always** use `AuthService.idToken` — never re-read Cognito storage directly.
- HTTP requests to `environment.apiUrl` get the bearer attached **automatically** by `AuthInterceptor`. Don't add headers manually.
- Group/admin checks via `AuthService.isAdmin` only.

## API integration

- Each backend resource has a service: `OrderService`, `ProductService`, `PaypalService`, `CouponService`, `ReviewService`, `WishlistService`, `AdminToolsService`.
- API URL is `${environment.apiUrl}/<resource>`.
- Methods return `Observable<T>` typed against the API response.
- Don't subscribe in services; let components subscribe (or use `async` pipe).

## State management

- No NgRx / signals.
- `BehaviorSubject` for hot streams (`AuthService.currentUser$`).
- `localStorage` for persistence (cart, recently-viewed, theme, "remember me").
- `sessionStorage` for tab-scoped persistence (Cognito tokens when "remember me" is off).

## Forms

- Reactive forms (`FormBuilder`) preferred over template-driven where validation is non-trivial (auth, checkout, admin product editor).
- Template forms are fine for simple search / single-input components.

## Environment files

- Three: `environment.ts`, `environment.dev.ts`, `environment.prod.ts`. Never commit real prod values to `environment.prod.ts` — the CI overwrites it.
- Use `environment.apiUrl`, `environment.cognitoUserPoolId`, `environment.cognitoClientId`, `environment.cognitoRegion`, `environment.paypalClientId`.

## Styles

- SCSS, component-scoped via Angular's default view encapsulation.
- Global theme variables in `src/styles.scss` (if used; otherwise consider colocating).
- Avoid `::ng-deep`. Use CSS variables for theme overrides.

## Internationalisation

- No formal i18n today. Customer-facing strings are German; engineering English.
- When adding copy: keep it in German in templates; do not hard-code in services (e.g. error messages should come from the backend).

## Don'ts

- **Don't** call `localStorage.getItem('CognitoIdentityServiceProvider.…')` directly — use `AuthService`.
- **Don't** subscribe inside services; return Observables, let consumers subscribe.
- **Don't** add HTTP headers for auth — the interceptor does it.
- **Don't** mutate state across unrelated services; route side effects through a service that owns that domain.
- **Don't** introduce a new global singleton without putting it in `core/services/`.

## Testing

- No specs in the repo yet. See [testing.md](./testing.md).
- When adding tests, use Karma + Jasmine (Angular default).
- Service tests: mock `HttpClient` with `HttpTestingController`.
- Component tests: use `TestBed.createComponent`; stub services with class doubles.

## Build commands

```bash
cd frontend
npm install
npm start                 # local dev (apiUrl = http://127.0.0.1:3000)
npx ng build --configuration=production  # prod build
```

`environment.prod.ts` is **generated** by `deploy-prod.yml` from CloudFormation outputs; locally, edit `environment.dev.ts` only after a dev deploy.
