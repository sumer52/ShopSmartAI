# Production readiness audit — 2027-01-02 (preview branch only)

Scope: ShopSmart AI only. Live frontend, live backend API probes
(fetch only, no browser), and the repository at production `main`
(a25a6d6). No production merge/deploy, no paid services, no secrets,
no fabricated products/prices/reviews. Historical prices stay labelled
historical; retailer offers/reviews remain 0 without authorized feeds;
Secure Pay stays disabled.

## Live evidence (2027-01-02, Asia/Kolkata afternoon)

- Frontend `https://shopsmartai-app.vercel.app/` 200 in 0.60s, CSP,
  HSTS (Vercel), X-Frame-Options DENY, nosniff, referrer/permissions
  policies present.
- Backend cold: `/health` timed out at 30s, then `/` 200 in 11.56s
  (free-Render cold start, known limit). Warm `/health` 0.35s,
  catalog_count 45,650, assistant_version 0.7.6.
- Warm categories 0.18s; first `q=laptop` search 19.46s, repeat 0.35s
  (cache); first laptop-under-₹60,000 chat 28.56s, repeats ~1s;
  smartphones chat 3.67s. Cold distinct scopes remain the main
  performance risk on the free tier.
- CORS: evil origin preflight 400, production origin 200. Guest chat
  without device credential 401 with a clear message. `/api/metrics`
  403 without token. Chat answer used plain language with an explicit
  historical-price note.
- `/docs` and `/openapi.json` were publicly reachable (200), and
  `/health` exposed provider-configuration flags and cache internals.

## Fixed on this branch

1. API docs off by default (`SHOPSMART_ENABLE_DOCS=1` opts in);
   `/` no longer advertises `/docs`. FastAPI version aligned to 0.7.6.
2. `/health` trimmed to liveness: status, database label (kept for
   the current frontend), catalog count, version, and the capability
   flags the frontend reads. Provider/cache/schema internals removed.
3. Signed-in chat is now rate-limited per user (20/min, same as
   guests); previously only guests were bounded.
4. Expensive catalog GETs (search/filters/price-range/brands/
   archive-search/products) are rate-limited per guest device
   (120/min, separate bucket). The frontend now sends its guest
   device header on those paths. Requests without the header are not
   IP-limited: visitors share the Render proxy IP and would lock each
   other out. This is abuse friction, not a security boundary — the
   header can be rotated.
5. CSP `connect-src` narrowed from any `https:` origin to the
   production/staging backends and `*.neon.tech` (auth). Verify the
   Vercel `VITE_API_BASE` value matches before merging.
6. Homepage copy: "Loading live catalog counts…" → "Loading catalog
   counts…" (counts are from the historical catalog).
7. CI now runs the frontend test suite (`npm test`), not only
   check+build.
8. Stale backend tests updated to documented intentional behaviour:
   lens-protector sub-type granularity, plain-language explanations,
   pool/derived entry caps raised 2026-12-31 (row caps unchanged:
   20,000/12,000), prewarm `facets-type` step. Semantic-index training
   test now skips when optional numpy/sklearn are absent instead of
   failing. Baseline was 456 pass / 8 fail / 1 skip; now 467 pass /
   2 skip. Frontend 145/145 (was 142), production build passes,
   security scan: 0 secret-shaped findings.

## Deferred, with reasons

- Cold distinct-scope latency (19–29s first hit): heavy-work
  concurrency is 1 on a 512MB free instance; raising it risks the
  documented OOM crash-loop. Redis/paid infra not justified without
  traffic evidence. Next safe step is measuring which stage (pool
  fetch, ranking, LLM) dominates a cold chat via the token-gated
  metrics/slow-request logs, then targeted caching.
- Catalog migration/repair and duplicate variants: need owner
  approval, manifest, backup and rollback rehearsal (unchanged).
- Live retailer offers/reviews (0) and Secure Pay: blocked on
  authorized feeds and provider/merchant setup. Never fake/scrape.
- Signed-in OTP, physical-device, screen-reader and Lighthouse/axe
  browser gates: not run in this pass (no live browser); no scores
  are claimed. `npm audit` could not run (registry policy 403), so
  dependency vulnerability status is unverified, not clean.
- `/api/config` still returns the Neon Auth URL — required by the
  frontend sign-in client; it is a public client endpoint, not a
  secret.

## Rollback

Preview branch only; production is untouched. If merged later and a
regression appears, revert the merge commit (single branch, no schema
or data changes) and redeploy the previous frontend/backend builds.
