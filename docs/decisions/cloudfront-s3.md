# Why CloudFront + S3 for the SPA

## Decision

The Angular SPA is built to static files, uploaded to a **private** S3 bucket, and served through CloudFront with Origin Access Control (sigv4). Product images live in a separate, public-read S3 bucket.

## Benefits

- **Static hosting cost is essentially free** at this scale (CloudFront PriceClass_100, byte-billed).
- **Global edge cache + HTTP/3** without infrastructure work.
- **Aggressive caching**:
  - Hashed JS/CSS/font assets → `public, max-age=31536000, immutable`.
  - `index.html` → `no-cache, no-store, must-revalidate`.
- **SPA fallback** via `CustomErrorResponses` (403/404 → `/index.html` 200) keeps deep links working without server-side routing.
- **OAC keeps the bucket private**. Direct `s3://` access is blocked; CloudFront is the only door.

## Tradeoffs

- **CloudFront invalidations** are needed after every deploy (`/*`). Cheap but worth knowing about.
- **No SSR** — search engines see a stub `index.html` until JS runs. Mitigated for product pages by `SeoService` updating `<title>` / meta, but truly indexable pages would need SSR / pre-rendering.
- **Two buckets**, two CORS configs. Product images need public read for `<img>` use; frontend bucket does not.
- **Custom domain coupling**. ACM cert must live in us-east-1 for CloudFront. The cert stack is a separate manual workflow (`deploy-cert.yml`).

## Operational implications

- Frontend deploy = `aws s3 sync` + `aws cloudfront create-invalidation`. Both happen at the tail of `deploy-prod.yml`.
- 403/404 → `/index.html` means a user visiting `/products/12345` gets the SPA bootstrap; Angular's router handles the 404 logic if the product doesn't exist.
- Long cache TTLs on hashed assets are safe because every Angular prod build emits new filenames.

## Limitations / when to revisit

- **No WAF**. CloudFront can attach AWS WAF rules; not configured today.
- **No request logging**. CloudFront access logs are disabled. Useful for debugging caching, geo-distribution, abuse — worth a `LogDestination: S3` once we have a reason to look.
- **No origin failover**. Single S3 bucket, single region. CloudFront couldn't fail over if eu-central-1 S3 went down.
- **PriceClass_100** limits edge presence to NA + EU. Expand to PriceClass_200 / _All if the shop targets APAC.
