# ShopSmart AI V3.5 — premium frontend verification

Verification date: 29 December 2026 (IST). The candidate is based on `edfab3b85e5d983ccad8d34b6d089a9d4b28989e` on PR #3. Source code, dependency lock, CI and evidence are versioned together. No production database or API configuration changed.

## Production audit (read-only)

- Vercel project `shopsmartai-app` reports latest production deployment READY. Public https://shopsmartai-app.vercel.app/ served HTTP 200; its JavaScript contains the configured https://shopsmartai-backend.onrender.com API base.
- Render service `shopsmartai-backend` is live on **main**, commit `d846ba514cbf86a63138c0535ab5a133f45777d8`, preceding the V3 PR. No Render PR preview service is configured.
- First `GET /health` timed out after 12 seconds; retry HTTP 200 in 2.8s, reporting Neon PostgreSQL, 45,650 catalog records, Groq and auth configured. This is not authenticated account or LLM verification.
- Live `GET /api/categories`: HTTP 200, 24 categories; `GET /api/products/search?q=iPhone+13&limit=2`: HTTP 200, 15 matching records; both allow the exact production Vercel origin via CORS.
- **Release blocker:** `GET /api/v3/capabilities` on production returned HTTP 404. The V3.5 frontend depends on V3 backend endpoints; do not publish it against the old backend. A controlled backend/database migration and coordinated frontend build, plus production smoke and authenticated isolation verification, must precede promotion.
- Baseline before screenshots: [run 52309451310](https://github.com/sumer52/ShopSmartAI/actions/runs/52309451310), artifact [18056296075](https://github.com/sumer52/ShopSmartAI/actions/runs/52309451310/artifacts/18056296075). Both prior regression and PostgreSQL jobs passed.

## Design and code changes

`frontend/index.html`: global ambient layers, desktop collapse control, evidence-only featured section, live feedback and labelled modes.
`frontend/style.css`: brand tokens and responsive editorial layout, device-aware motion, modal and drawer transitions, product photos and zoom, native scrolling, sticky composer.
`frontend/app.js`: Motion mini entrances, persisted motion preference, real catalog featured queries, shortlist feedback/focus, drawer inert states, labelled upload, safe source links and dismissed source dialog handling.
`frontend/shopping-ui.js`: accessible native image gallery, bounded navigation, lazy image decode and zoom with return to details.
`frontend/package.json`, lock file: dev-only axe-core, JS syntax check. Existing backend, schema, datasets and production configuration unmodified.
`scripts/browser_smoke.py`, `.github/workflows/shopsmart-quality.yml`: built-site browser testing, responsive screenshots, axe, performance observers, preserved functional regressions.
`scripts/frontend_catalog_smoke.py`: separate local genuine catalog run against an isolated copy (optional Lighthouse).
`frontend/DESIGN.md`: current design, repository/license decisions.

## Evidence and reproducing

```sh
cd frontend
npm ci
npm run check
npm run build
npm audit --omit=dev
cd ..
python -m unittest discover -s tests -v
python -m playwright install --with-deps chromium
python -m scripts.browser_smoke
# Optional, on an authorized licensed catalog copy (not staging/production credentials):
python -m scripts.frontend_catalog_smoke --catalog /path/to/core.sqlite
# LIGHTHOUSE_BIN can point to the installed Lighthouse executable.
```

Browser run: Linux x86_64, Python 3.12.16, Node 24.24.0, Chromium 158.0.8127.0, Playwright 1.62.0; source dependencies from lock. Browser tests target **Vite production preview**, not dev server. Disposable fixture database proves UI/API interactions but is not evidence of source-product provenance. Separate genuine dataset run verifies 45,650 source records, three real photographed goods, matching IDs, title, prices, and source photo credits, and 17 search result cards; actual image decode and product detail verified.
Performance: Lighthouse 13.9.1, local isolated genuine catalog, default mobile simulated throttling; performance 97, accessibility 100, LCP 783.35 ms, CLS 0.00205, TBT 184.33 ms. Not field INP or a guarantee of mobile hardware frame rate. Playwright browser metrics and axe results are archived in `artifacts/test-results/v35-frontend-quality.json`; genuine catalog and Lighthouse summary in `artifacts/test-results/v35-real-catalog-report.json`.
The prior full Python suite passed 113/113; frontend syntax check and Vite build succeeded. npm production dependency audit reported 0 known vulnerabilities. Lighthouse/a11y test scope is home plus automated checks listed in the browser report; it is not a complete manual screen-reader audit.

## Release gate

Candidate local build and functional tests are evaluated separately from production. No backend API was modified. Production release **NO-GO** until the backend release and coordinated Vercel deployment pass smoke tests. Review-text usage rights, full image coverage, real-device speech (Hindi/Telugu/English), production authenticated account and data deletion checks and broad size-chart coverage remain limited or blocked from V3.4. Auth configuration is present, but no live sign-in or account modification was performed. No new live pricing/stock claims. No field INP or device FPS benchmark. The full V3 evidence matrix remains authoritative for application-wide completion; frontend verification does not raise every backend feature to VERIFIED.

### Final regression scope and audit history

Ten axe audit states (desktop/mobile homes, comparison, detail, voice and image-upload dialogs) produced no violations at the final local run. Seven viewport checks (six requested widths plus 1366) passed, including composer bounds and separate overflow checks. The built frontend's complete disposable test passed: typo search, semantic search, dual budget count/selection, chat, regeneration, edit, history rename/delete, stop, gift, bundles, data audit, account-unconfigured state, save/compare/clear, preferences, quick reply, filters, image error and success, carousel/zoom, imported fixture reviews/size guides, browser voice adapter and recording fallback, mobile overlay and background controls. Product media tests with disposable fixtures are not genuine review or speech recognition evidence.

Earlier runs exposed an immediate visibility assertion race on collapsing navigation (fixed by waiting for expected state) and missing mobile select name (fixed with accessible label). An expanded desktop-to-mobile test timed out waiting for a mobile budget panel after many requests against a single proxy IP; guest limit is 20/minute. The final test isolates viewport cases by starting a fresh disposable API process using its existing test DB. Production rate limits are unchanged. This test isolation is not a claim of production concurrency verification. No failing assertions were removed; the verified regression was re-run.

Final repeat on the same genuine-catalog lab after the final accessibility/source-link edits: Lighthouse performance 100, accessibility 100, LCP 776.69 ms, CLS 0.000176, TBT 61 ms. Both repeat measurements are retained rather than selecting only the faster run (initial run 97/100 performance and 100/100 accessibility). The maximum observed desktop event duration after local sidebar interaction was 48 ms; this is not field INP. Full dependency audit (including dev dependencies) also returned zero advisories. See `v35-real-catalog-initial.json`, `v35-real-catalog-report.json`, `v35-npm-audit-summary.json`, `v35-build-summary.json` and `v35-production-audit.json`.
