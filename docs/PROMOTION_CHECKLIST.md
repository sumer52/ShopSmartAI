# ShopSmart AI V4 — Promotion Checklist

Branch `fix/audit-gaps-v4` → staging (`shopsmart-v4-advisor`) → production.
**No deploy or push without explicit user approval at each step.**
Context: public site is old `main`; V4 staging backend
`https://shopsmartai-v4-staging.onrender.com` (health 200, v0.7.6 at audit
time), staging frontend Vercel-protected. See
`docs/FIX_REPORT_2026-12-30.md` and `docs/AUDIT_27_CATEGORIES_2026-12-30.md`.

## 0. Preconditions / blockers (resolve or explicitly accept)

- [ ] **Retailer offers / permitted reviews = 0** — known limitation, content
      rights blocker. Decide: promote without them (UI must stay honest — no
      fabricated offers/reviews) or wait.
- [ ] **Signed-in E2E not run** — sign-in → resend after 401, cloud sync,
      guest→account merge. Run against staging before production.
- [ ] **Real-device check not run** — at least one Android + one iOS pass
      (layout, chat, compare, deep links).
- [ ] **Lighthouse not run** on the new build (perf/a11y/SEO scores unknown).
- [ ] Promptfoo eval + live Groq chat not run (deterministic eval passes;
      config updated). Run promptfoo against a local/staging server.
- [ ] Semantic test (`test_v32`) needs optional `requirements-semantic.txt`
      deps in CI for a fully green suite; currently 178 passed / 1 failed
      (that test) / 451 subtests.
- [ ] Catalog data quality: placeholder ₹1/₹99 prices, rotated specs, stub
      categories, `Other` 1,128 unclassified — flagged/demoted by code, not
      cleaned. Decide whether a repair pass gates promotion.

## 1. Code readiness

- [ ] Review full diff on `fix/audit-gaps-v4` (15 modified + 10 new files;
      list in fix report). No secrets in code/chat — verify with a scan.
- [ ] Backend: `pytest tests -q` green except known semantic-deps failure.
- [ ] Frontend: `npm run check`, `npm test` (5/5), `npm run build` pass;
      `dist/` contains `robots.txt`, `sitemap.xml`, `404.html`.
- [ ] Confirm Vercel project root is `frontend/`; if root is repo root, move
      `frontend/vercel.json` up before deploying (headers/caching/404 depend
      on it).
- [ ] Pin CSP `connect-src` to exact API + Neon Auth origins (currently
      `https:` permissive) once staging origins are confirmed.

## 2. Environment variables (names only — set values in host dashboards)

Backend (Render): `GROQ_API_KEY`, `GROQ_MODEL`, `DATABASE_URL`,
`NEON_AUTH_BASE_URL`, `NEON_AUTH_JWKS_URL`, `FRONTEND_ORIGINS`,
`AI_DAILY_LIMIT`, `AI_GLOBAL_DAILY_LIMIT`, `TAVILY_API_KEY`,
`WEB_DAILY_LIMIT`, `WEB_MONTHLY_LIMIT`, `GUEST_AI_DAILY_LIMIT`,
`VOICE_TRANSCRIPTION_ENABLED`, `VOICE_TRANSCRIPTION_PROVIDER`,
`VOICE_LOCAL_MODEL_PATH`, `VOICE_LOCAL_ALLOWED_LANGUAGES`, `METRICS_TOKEN`,
`CATALOG_IMPORT_TOKEN`, `SHOPSMART_LOCAL_RESEARCH_EVIDENCE`,
`SHOPSMART_SEMANTIC_INDEX`, `SHOPSMART_VISUAL_MODEL`, `SHOPSMART_VISUAL_INDEX`.

- [ ] `FRONTEND_ORIGINS` includes the exact staging + production frontend
      origins (CORS is strict; guest header `X-ShopSmart-Guest` must pass).
- [ ] AI/web daily+monthly limits set to intended production values.
- [ ] Frontend build-time API base points at the intended backend per env.

## 3. Migration / data (staging first, backup before any write)

- [ ] Snapshot/backup staging DB; record restore point.
- [ ] Dry-run taxonomy/brand re-migration + catalog import scripts
      (`scripts/migrate_v3.py`, `scripts/import_dataset.py`,
      `scripts/repair_catalog_quality.py` — confirm current entry points in
      `docs/DEPLOYMENT_VERIFICATION.md`) against a copy; diff category counts
      vs the 27-category audit baseline (45,650 records).
- [ ] Apply to staging DB only after dry-run review. Query-time guards work
      without this step; stored-type normalization does not.
- [ ] Verify no category disappears unexpectedly (`Gaming` absent live,
      `Other` bucket) and counts reconcile.

## 4. Staging verification (after staging deploy, with approval)

- [ ] `GET /health` 200; version bumped as expected.
- [ ] Re-run `scripts/audit_27_categories.py` fresh (≤60 GETs) against
      staging; re-score per-category verdicts; probes must show devices
      first for `q=laptop`, `q=iPhone 13`, `Smartphones&max_price=10000`.
- [ ] Guest chat: fresh browser, no account → chat works via guest
      credential; bare request without credential → 401 with clear detail;
      frontend 401 path shows sign-in CTA, message preserved.
- [ ] Chat eval spot-checks live: Hinglish, Hindi, Telugu, gibberish
      clarification, impossible budget, follow-up compare, preference change.
- [ ] Headers live: CSP/nosniff/frame on frontend + `/api/*`; `/assets/*`
      immutable; `index.html` must-revalidate; robots/sitemap/404 served;
      canonical/OG correct; deep links `?q=`, `?category=` work.
- [ ] Cold start: first load after idle shows waking state, then recovers.
- [ ] Signed-in E2E + real-device + Lighthouse (blockers above) completed
      or explicitly waived by user.

## 5. Production promotion (only on explicit approval)

- [ ] Merge/promote path agreed (V4 branch → production branch); public
      `main` replaced deliberately, not by accident.
- [ ] Production env vars set (names in §2); production DB backup taken;
      migration dry-run repeated against production copy.
- [ ] Deploy backend, verify health + probes, then frontend; verify
      headers/SEO/404 on the public domain.
- [ ] Smoke: search, category+price filter, guest chat, sign-in, compare.

## 6. Rollback

- [ ] Backend: redeploy previous Render build (record current staging/
      production build IDs before promoting).
- [ ] Frontend: Vercel instant rollback to previous deployment.
- [ ] DB: restore pre-migration snapshot if taxonomy/import corrupts counts;
      note query-time guards are code-only and roll back with the build.
- [ ] Trigger criteria: health failures, search/chat error spike, category
      counts off by >1%, auth breakage.

## Readiness verdict (2026-12-30)

Code fixes complete and locally tested on `fix/audit-gaps-v4`; **not ready
to promote** until §0 blockers are resolved/waived and §4 staging
verification passes. Production remains the old release and is **not fixed**
by this branch until promoted.
