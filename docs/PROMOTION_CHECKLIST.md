# ShopSmart AI V4 — Promotion Checklist

Branch `fix/audit-gaps-v4` → staging (`shopsmart-v4-advisor`) → production.
**No deploy, push, or DB write without explicit user approval at each step.**
Public site is still the old `main` release; production is **not** fixed by
any of this until promoted. Evidence:
`docs/STAGING_VERIFICATION_2026-12-30.md`,
`docs/AUDIT_27_CATEGORIES_2026-12-30.md`,
`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`.

## Current status (2026-12-30, after PR #9)

- **Backend staging live**: PRs #6–#9 merged into `shopsmart-v4-advisor`
  and verified live on `https://shopsmartai-v4-staging.onrender.com`
  (health 200, `catalog_count 45650`, assistant 0.7.6, Neon PostgreSQL).
  PR #9 (merge `1217f85`, live by 19:15 IST): iPhone 15 case chat/search
  exact cases only (42), Lava A2 colour-variant dedupe. 27-category audit:
  P1 0, P2 13, P3 12, PASS(sample) 2; no 502/429 in verification probes.
- **Frontend preview live (HTTP-verified), not production**: Vercel preview
  `dpl_52apyQ74MWnwcp2AHnwkfAFfFGBM`
  (`https://shopsmartai-4mc0qy5ev-sumer7.vercel.app`, SSO-protected) serves
  current worktree frontend with SEO/meta/robots/sitemap/custom 404/
  security headers; `/api/*` + `/health` rewrite to staging backend on
  non-production hosts only (`frontend/vercel.json` host guard).
  Production still serves the 2026-12-28 build. Preview provenance is a
  manual upload of uncommitted worktree changes on `258fe84` (Vercel
  `meta: {}`); git-connected deploys are still not set up.
- **Local-only, not yet in a PR** (this worktree): cold-latency pass
  (superset pool derivation, pool facets, broader startup prewarm),
  lens-vs-screen protector granularity, catalog migration dry-run
  manifest/SQL. Needs its own PR + staging deploy + live re-verification
  before it counts toward promotion.
- **Tests (local)**: backend 292 passed + 1 known failure
  (`test_v32` semantic index needs optional `requirements-semantic.txt`
  deps, e.g. numpy) + 1129 subtests; frontend `npm run check` ✅,
  `npm test` 18/18, `npm run build` ✅.

## 0. Preconditions / blockers (resolve or explicitly accept)

- [ ] **Cold distinct-query latency on Render free instance** — PR #9 live:
      cold `q=laptop` 7.84s, cold HP-exclusion chat 13.70s (warm/accessory/
      phone paths 0.42–1.99s, no 502). Local synthetic (17k laptops,
      `scripts/perf_profile.py`) after the local cold-latency pass: cold HP
      chat 5.24s → 3.27s, sequential distinct Dell chat 2.17s → 1.07s,
      first search after prewarm 3ms, first HP chat after prewarm 1.22s.
      Still to verify live after deploying that pass; consider Render
      instance size / keep-warm before promotion. Prewarm is sequential,
      time-budgeted (`SHOPSMART_WARM_BUDGET_S`, default 90s), memory
      bounded (≤3 pools/≤60k light rows); `SHOPSMART_WARM_CACHE=0`
      disables it.
- [ ] **Retailer offers / permitted reviews = 0** — content-rights blocker
      (`retailer: null`, `purchase_url: null`, price freshness unknown).
      Decide: promote without them (UI must stay honest — no fabricated
      offers/reviews) or wait for retailer authorization.
- [ ] **Signed-in E2E not run** — sign-in → resend after 401, cloud sync,
      guest→account merge, guest/signed-in chat POST through the preview
      rewrite. Needs a logged-in browser session on the preview URL.
- [ ] **Real-device check not run** — at least one Android + one iOS pass
      (layout, chat, compare, deep links).
- [ ] **Lighthouse not run** on the new build (perf/a11y/SEO scores unknown).
- [ ] Promptfoo eval + live Groq chat not run (deterministic eval passes).
- [ ] Catalog data quality: placeholder ₹1/₹99 prices, rotated specs, stub
      categories, `Other` 1,128 unclassified, `Gaming` absent — flagged/
      demoted/quarantined by query-time code, not cleaned in DB. Migration
      prep exists (see §3); decide whether a repair pass gates promotion.
- [ ] Semantic test (`test_v32`) needs optional deps in CI for a fully
      green suite (292 passed / 1 failed locally, that test).

## 1. Code readiness

- [ ] Land local worktree changes via PR(s) into `shopsmart-v4-advisor`
      (cold latency + protector granularity + manifest/docs + frontend
      `vercel.json`); review full diff; secret scan (no secrets in code).
- [ ] Backend: `pytest tests -q` green except known semantic-deps failure.
- [ ] Frontend: `npm run check`, `npm test` (18/18), `npm run build` pass;
      `dist/` contains `robots.txt`, `sitemap.xml`, `404.html`.
- [ ] Connect Vercel project to git with root `frontend/` (or record
      commit + dirty state per manual deploy). Confirm production
      `VITE_API_BASE` points at the production backend; add any custom
      production domain to both `missing` host guards in
      `frontend/vercel.json` (pinned by frontend guard test).
- [ ] Pin CSP `connect-src` to exact API + Neon Auth origins once
      production origins are confirmed.

## 2. Environment variables (names only — set values in host dashboards)

Backend (Render): `GROQ_API_KEY`, `GROQ_MODEL`, `DATABASE_URL`,
`NEON_AUTH_BASE_URL`, `NEON_AUTH_JWKS_URL`, `FRONTEND_ORIGINS`,
`AI_DAILY_LIMIT`, `AI_GLOBAL_DAILY_LIMIT`, `TAVILY_API_KEY`,
`WEB_DAILY_LIMIT`, `WEB_MONTHLY_LIMIT`, `GUEST_AI_DAILY_LIMIT`,
`VOICE_TRANSCRIPTION_ENABLED`, `VOICE_TRANSCRIPTION_PROVIDER`,
`VOICE_LOCAL_MODEL_PATH`, `VOICE_LOCAL_ALLOWED_LANGUAGES`, `METRICS_TOKEN`,
`CATALOG_IMPORT_TOKEN`, `SHOPSMART_LOCAL_RESEARCH_EVIDENCE`,
`SHOPSMART_SEMANTIC_INDEX`, `SHOPSMART_VISUAL_MODEL`, `SHOPSMART_VISUAL_INDEX`.
Optional perf: `SHOPSMART_CACHE_TTL_S`, `SHOPSMART_POOL_TTL_S`,
`SHOPSMART_RANK_TTL_S`, `SHOPSMART_HEAVY_CONCURRENCY`, `SHOPSMART_DB_POOL`,
`SHOPSMART_WARM_CACHE`, `SHOPSMART_WARM_BUDGET_S`.

- [ ] `FRONTEND_ORIGINS` includes exact staging + production frontend
      origins for direct cross-origin calls (CORS is strict; guest header
      `X-ShopSmart-Guest` must pass). Preview same-origin rewrite does not
      need it for catalog/chat.
- [ ] AI/web daily+monthly limits set to intended production values.
- [ ] Frontend build-time `VITE_API_BASE` points at the intended backend
      per environment (production build must embed production backend).

## 3. Migration / data (staging first, backup before any write)

Catalog migration prep is ready but **nothing has been written**:
`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md` (218 audit-sample records
machine-validated, 43 candidate reclassifications, 25 uncertain →
review queue, expected staging counts if only those candidates applied:
45,650 → 45,650, per-category deltas listed) +
`docs/CATALOG_MIGRATION_DRY_RUN_2026-12-30.sql` (guarded: aborts by
default, per-record UPDATEs guarded on expected current category,
backup snapshot tables, preflight/post-check count assertions) +
`docs/CATALOG_MIGRATION_ROLLBACK_2026-12-30.sql`. Regenerate with
`scripts/catalog_change_manifest.py` (see manifest doc); executable SQL
requires `--i-have-owner-approval` and still never connects to a DB.

- [ ] Owner approval of manifest + error-metrics sample + backup/rollback
      plan (explicit gate; sample-only manifest is not an all-record
      manifest — an all-record run needs an owner-approved read-only
      staging DB export first).
- [ ] Snapshot/backup staging DB; record restore point + checksum +
      per-category counts. Verify preflight assertions still match live
      staging counts (drift intentionally aborts the SQL).
- [ ] Apply to staging DB only after dry-run review; verify counts match
      expected after-counts exactly; re-run 27-category audit.
- [ ] Production DB: repeat backup + dry-run against a production copy
      before any production write. Query-time guards work without this
      step; stored-type normalization does not.

## 4. Staging verification (after each staging deploy, with approval)

- [ ] `GET /health` 200; version + `cache` stats sane (prewarm populated
      pools/browse/facets within ~2 min of deploy).
- [ ] Cold probes on a fresh instance: `q=laptop`, HP-exclusion chat,
      distinct Dell/budget chat, `q=iPhone 15 case`,
      `q=iPhone 15 screen protector` (screen above lens, exact only),
      `q=iPhone 15 lens protector` (lens above screen, exact only).
      Record timings; no 502/429.
- [ ] Re-run `scripts/audit_27_categories.py` (≤60 GETs); probes show
      devices first for `q=laptop`, `q=iPhone 13`,
      `Smartphones&max_price=10000`; strict totals reconcile.
- [ ] Guest chat: fresh browser, no account → chat works via guest
      credential; bare request without credential → 401 with clear detail;
      frontend 401 path shows sign-in CTA, message preserved.
- [ ] Chat spot-checks live: Hinglish, Hindi, Telugu, gibberish
      clarification, impossible budget, follow-up compare, preference
      change.
- [ ] Headers live: CSP/nosniff/frame on frontend + `/api/*`; `/assets/*`
      immutable; `index.html` must-revalidate; robots/sitemap/404 served;
      canonical/OG correct; deep links `?q=`, `?category=` work.
- [ ] Cold start: first load after idle shows waking state, then recovers;
      prewarm completes in background (check Render logs `cache_warm`).
- [ ] Signed-in E2E + real-device + Lighthouse (§0) completed or
      explicitly waived by user.

## 5. Production promotion (only on explicit approval, exact steps)

1. Record current production build/deployment IDs (Render + Vercel) and
   staging build ID being promoted; take production DB backup (§3).
2. Merge/promote path agreed: `shopsmart-v4-advisor` → production branch
   deliberately (public `main` replaced on purpose, not by accident).
3. Set production env vars (§2 names); confirm `FRONTEND_ORIGINS` and
   frontend `VITE_API_BASE` production values.
4. Deploy backend to production; verify `/health` 200, `catalog_count`,
   prewarm `cache` stats, cold/warm probes (§4) on production backend.
5. Deploy frontend to production (promote verified preview tree or
   production deploy of same commit); verify headers/SEO/robots/sitemap/
   404 on the public domain and that API calls hit the production
   backend (not the staging rewrite — host guard is backstop only).
6. Smoke on public domain: search, category+price filter, guest chat,
   sign-in, compare, deep links.
7. Watch logs/metrics for the first hour: health, 5xx/429, slow-op logs
   (`shopsmart.perf`), AI/web quota consumption.

## 6. Rollback

- [ ] Backend: redeploy previous Render build (IDs recorded in §5 step 1).
- [ ] Frontend: Vercel instant rollback to previous production deployment.
- [ ] DB: restore pre-migration snapshot, or replay
      `docs/CATALOG_MIGRATION_ROLLBACK_2026-12-30.sql` (guarded; reverse
      UPDATEs keyed on candidate category); verify per-category counts
      match pre-migration counts exactly before reopening traffic.
      Query-time guards are code-only and roll back with the build.
- [ ] Trigger criteria: health failures, search/chat error spike,
      category counts off by >1%, auth breakage, cold latency causing
      timeouts/502s under real traffic.

## Readiness verdict (2026-12-30)

Staging backend (PR #6–#9) and frontend preview are live and verified at
HTTP/probe level; **not ready to promote** until §0 blockers are resolved
or explicitly waived, the local cold-latency/protector/manifest work is
landed via PR and re-verified live on staging, and §4 passes including
signed-in/device/Lighthouse. Production remains the old release.
