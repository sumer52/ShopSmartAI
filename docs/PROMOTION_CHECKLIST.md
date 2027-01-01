# ShopSmart AI V4 — Promotion Checklist

Branch `fix/audit-gaps-v4` → staging (`shopsmart-v4-advisor`) → production.
**No deploy, push, or DB write without explicit user approval at each step.**
Public site is still the old `main` release; production is **not** fixed by
any of this until promoted. Evidence:
`docs/STAGING_VERIFICATION_2026-12-30.md`,
`docs/AUDIT_27_CATEGORIES_2026-12-30.md`,
`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`.

## Current status (2026-12-30, after PR #12 P1 + env mitigation)

- **P1 crash loop (PR #12, `a0bae3e`, live 22:59 IST)**: staging
  restarted every ~1–2 min 23:00–23:10 IST (health 200/502, chats
  502, `q=laptop` 14.5 s) as prewarm retained two annotated pools
  (32,744 rows) plus browse/sorted entries and title-keyed classifier
  caches on the free 512 MB instance. **Env mitigation applied by
  main agent**: `SHOPSMART_WARM_CACHE=0` +
  `SHOPSMART_DERIVED_POOL_MAX_ROWS=0` via Render API, deploy
  `dep-dcqk496c6qcc73aiek4g`. Verified stable 23:12–23:19 IST (no
  502/restart, derived 0/0, HP/Dell/Samsung/case chats correct but
  cold: `q=laptop` 15.81 s, HP chat 21.71 s). Memory-bound hotfix
  code defaults are in the local worktree only (see
  STAGING_VERIFICATION "P1 hotfix"); **do not remove the env
  mitigation until the hotfix is deployed and re-verified live.**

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
  manifest/SQL, and the cold-chat TTL + caching pass (1800s pool/
  browse/facet/count TTLs, 900s rank, bounded derived-pool LRU,
  identity flags precomputed on pool rows, generation-bump
  invalidation; user chose free Render, no paid upgrade — see
  STAGING_VERIFICATION "Cold-chat TTL + caching pass"). Needs its
  own PR + staging deploy + live re-verification before it counts
  toward promotion.
- **Tests (local)**: backend 311 passed + 1 known failure
  (`test_v32` semantic index needs optional `requirements-semantic.txt`
  deps, e.g. numpy) + 1129 subtests; frontend `npm run check` ✅,
  `npm test` 18/18, `npm run build` ✅.

## 0. Preconditions / blockers (resolve or explicitly accept)

- [ ] **Cold distinct-query latency + memory bound on Render free
      instance (P1)** — PR #11 live: prewarmed `q=laptop` 0.29s, cold
      HP chat 8.88s, Dell distinct 6.19s. PR #12 (1800s TTLs, derived
      LRU, identity flags) crash-looped staging; env mitigation
      (`SHOPSMART_WARM_CACHE=0`, `SHOPSMART_DERIVED_POOL_MAX_ROWS=0`)
      stabilised it cold-slow (`q=laptop` 15.81s, HP chat 21.71s,
      correct results). User chose to stay on free Render (no paid
      upgrade). Local P1 hotfix (not deployed): classifier/search lru
      caps 65536→4096 (token-set 1024), compact flags, base pool
      ≤2 entries/≤20k rows total, derived ≤2/≤12k, browse ≤6 /
      sorted ≤2 / facet ≤32 entries, prewarm = largest-category
      facets+browse only behind RSS guard (340MB) + 45s budget
      (`SHOPSMART_WARM_FULL=1` restores extra steps), heavy
      concurrency 1; TTLs stay 1800s. Synthetic: annotation retained
      86MB→18MB per 17k pool. Still to verify live after deploying
      the hotfix: probes with env mitigation on, then (with approval)
      mitigation removed — health cache + Render memory through
      prewarm and at +10 min (pool ≤20k rows, derived ≤12k, no
      restarts), HP/Dell/Samsung/case chats, 27-category audit.
      Stale risk: catalog writes bypassing the app (direct SQL) need
      a restart or lower TTLs — in-process import/migration clears
      caches with a generation bump.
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
      green suite (302 passed / 1 failed locally, that test).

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
Optional perf/memory (defaults in `.env.example`, sized for free
512MB after the P1; leave unset unless tuning):
`SHOPSMART_CACHE_TTL_S` (1800), `SHOPSMART_POOL_TTL_S` (1800),
`SHOPSMART_RANK_TTL_S` (900), `SHOPSMART_COUNT_TTL_S` (pool TTL),
`SHOPSMART_POOL_MAX_ENTRIES` (2), `SHOPSMART_POOL_MAX_ROWS` (20000),
`SHOPSMART_DERIVED_POOL_MAX_ENTRIES` (2),
`SHOPSMART_DERIVED_POOL_MAX_ROWS` (12000),
`SHOPSMART_BROWSE_MAX_ENTRIES` (6), `SHOPSMART_SORTED_MAX_ENTRIES`
(2), `SHOPSMART_FACET_MAX_ENTRIES` (32),
`SHOPSMART_IDENTITY_CACHE_MAXSIZE` (4096),
`SHOPSMART_SEARCH_CACHE_MAXSIZE` (4096),
`SHOPSMART_HEAVY_CONCURRENCY` (1), `SHOPSMART_DB_POOL`,
`SHOPSMART_WARM_CACHE`, `SHOPSMART_WARM_BUDGET_S` (45),
`SHOPSMART_WARM_MAX_RSS_MB` (340), `SHOPSMART_WARM_FULL` (0).
**Staging currently carries the P1 env mitigation**
`SHOPSMART_WARM_CACHE=0` + `SHOPSMART_DERIVED_POOL_MAX_ROWS=0` —
remove only after the memory-bound hotfix is deployed and verified
live (§4), with approval.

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

- [ ] `GET /health` 200; version + `cache` stats sane (prewarm
      populated the largest-category pool/browse within ~2 min of
      deploy; `pool_rows` ≤20k, `derived_pool_rows` ≤12k, no restart
      / cache reset over >10 min — P1 regression check).
- [ ] Cold probes on a fresh instance: `q=laptop`, HP-exclusion chat,
      distinct Dell/budget chat, `q=iPhone 15 case`,
      `q=iPhone 15 screen protector` (screen above lens, exact only),
      `q=iPhone 15 lens protector` (lens above screen, exact only).
      Record timings; no 502/429. Repeat HP/Dell chats warm, and
      re-check `/health` `cache` (incl. `derived_pool_*`,
      `cache_generation`) at +10 min — pools must still be warm
      (1800s TTL; prewarm previously expired at ~3 min).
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

Staging backend is live on PR #12 under the P1 env mitigation
(prewarm + derived pool disabled; stable but cold-slow) and the
frontend preview is live at HTTP/probe level; **not ready to
promote** until the memory-bound hotfix is landed via PR, deployed
to staging, re-verified live with the env mitigation removed (§0/§4
P1 checks + 27-category audit), remaining §0 blockers are resolved
or explicitly waived, and §4 passes including
signed-in/device/Lighthouse. Production remains the old release.
