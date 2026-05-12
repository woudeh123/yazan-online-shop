# docs-portal/

Static OpenAPI / Swagger UI for the Yazan Shop API.

```
docs-portal/
├── README.md                ← this file
├── openapi-base.yaml        ← info, servers, components, securitySchemes
├── public/                  ← shipped to S3 as-is (Swagger UI shell)
│   ├── index.html
│   └── 404.html
└── dist/                    ← generated; gitignored
    ├── openapi.yaml
    └── openapi.json
```

## How it works

1. **CI** runs `backend/scripts/generate_openapi.py`. The generator:
   - walks `backend/template.yaml` to discover every `HttpApi` route,
   - reads each handler's docstring + auth heuristics,
   - overlays curated metadata from `backend/scripts/operation_metadata.py`,
   - writes `docs-portal/dist/openapi.{yaml,json}`.
2. **CI** syncs `docs-portal/public/` + `docs-portal/dist/` to the
   `DocsPortalBucket` S3 bucket and invalidates the `DocsPortalDistribution`
   CloudFront distribution.
3. Users hit `swagger.<domain>` (prod) or `swagger-dev.<domain>` (dev) and the
   browser fetches `/openapi.json` from the same bucket.

The portal is **static** — no server, no build step. Editing
`docs-portal/public/index.html` is a deploy.

## Where to add new operation metadata

Edit `backend/scripts/operation_metadata.py`. Keys are `(METHOD, PATH)` exactly
as written in `template.yaml`. Missing keys produce a stub operation and a CI
warning.

## Local preview

```bash
cd backend
pip install pyyaml openapi-spec-validator
python scripts/generate_openapi.py
cd ..
python -m http.server -d docs-portal 8000
# Open http://localhost:8000/public/  (you'll see openapi.json under /dist/)
```

For a closer-to-prod preview, copy `dist/openapi.json` next to `public/index.html`.

## Cognito auth

The portal accepts a Cognito **ID token** in the strip at the top. It's
stored in `sessionStorage` only (never `localStorage`) and sent as
`Authorization: Bearer <token>` on every request. See
[/docs/api/authentication.md](../docs/api/authentication.md) for the token flow.
