# ShopSmart AI V4 — Fix Report 2026-12-30

Branch `fix/audit-gaps-v4` (from `origin/shopsmart-v4-advisor` @258fe84),
worktree `~/workspace/ShopSmartAI-v4-fix`. **Not deployed, not pushed, no
production/staging DB writes.** Public site remains old `main`; staging still
runs the pre-fix build, so none of this is live-verified yet.

Companion: `docs/AUDIT_27_CATEGORIES_2026-12-30.md` (per-category verdicts),
`docs/PROMOTION_CHECKLIST.md`.

## Baseline vs after (exact)

| Check | Baseline | After |
|---|---|---|
| Backend `pytest tests -q` (venv, requirements.txt+pytest) | 145 passed, 1 failed, 352 subtests | **178 passed, 1 failed (same), 451 subtests** |
| New `tests/test_audit_gaps_v4.py` | — | 33 passed, 99 subtests |
| Frontend `npm run check` | pass | pass |
| Frontend `npm test` | no test script existed | **5/5 pass** (new node:test harness) |
| Frontend `npm run build` | pass 4.60s, main JS 78.92 kB (gzip 26.72) | pass 3.94s, main JS 81.34 kB (gzip 27.46), CSS 45.40 kB; `dist/` gains robots.txt, sitemap.xml, 404.html |
| Audit script `--self-test` / `py_compile` | — | OK (0 API calls) |

The 1 backend failure is pre-existing/environmental both before and after:
`test_v32 semantic_index` needs optional `numpy`/`sklearn`
(`requirements-semantic.txt`, not installed). Coordinator re-ran backend +
frontend suites after integration: same 178/1/451 and 5/5.

Probe reproduction (local, before → after):
- `q=laptop`: mouse pad ₹78 / stickers ₹79 first → laptops first, accessories last.
- `category=Smartphones&max_price=10000`: ₹99 phone first → real phones first,
  ₹99 last + flagged, strap/cable/arm-bag excluded.
- Coding recommendation: Walker Celeron 4GB #2 (57.4) → last (30.8, gate
  `below`); HP/Lenovo 8–16GB top.
- Gibberish: generic ask → `intent=clarify` with choices.
- Guest bare POST: 401 kept (intended), contract clarified (below).
- Security headers: none → full set.

## 27-category audit summary

27 live categories (45,650 records; taxonomy `Gaming` absent live, `Other`
1,128 unclassified replaces it). Sampled cheapest-10 per category via
`scripts/audit_27_categories.py` (GET-only, 0.4s rate limit, hard cap 60;
60 calls used incl. a client-bug run). Verdicts: **P1 (2)** Smartphones,
Appliances; **P2 (16)** Automotive, Beauty & Personal Care,
Books & Stationery, Cameras, Computer Accessories, Fashion Accessories,
Footwear, Groceries, Headphones, Home & Kitchen, Laptops, Other, Other
Electronics, Services & Plans, Smartwatches, Sports & Fitness;
**P3 (4)** Clothing, Tablets, Televisions, Watches + raw spec keys nearly
everywhere; **PASS: 0**; untested 5 (2+16+4+5=27). Untested honestly: 5 small
categories' searches (Baby Care, Furniture, Pet Supplies, Tools & Hardware,
Toys & Games), per-category price boundaries except Automotive/Smartphones,
facets endpoint, recommendations/chat POSTs in the audit itself. A fresh
60-call script run covers all 27 + price filters for post-deploy verification.

## Backend fixes

- **Classification guard** (`backend/identity.py`, adapted from fix-kit):
  lead-phrase accessory evidence; "compatible for/with X" always wins;
  device-compound rule ("Laptop Mouse Pad", "iPhone 13 Case" = accessory)
  vs bundle protection ("laptop … with sleeve" stays device). Wired into
  `taxonomy.classify` final guard (dedicated laptop/smartphone datasets
  exempt), electronics accessory rule (+mouse pad/stickers/skin/cooling
  pad/arm bag/charger case), `retrieval.is_catalog_item` for all device
  categories. 17 accessory traps × 7 device categories parametrized.
- **Implausible price**: per-category INR floors (phone <₹1,000, laptop
  <₹3,000, …) → `implausible_price` flag + data-quality flag + reason +
  −25 score + browse demotion; budget-slider minimum no longer invented ₹99.
  Flagged/demoted, never deleted or repriced.
- **Search relevance before price**: `product_search.relevance_key` (match
  score + implied-category identity; accessory/implausible last; explicit
  accessory queries not demoted) in `search_catalog` and `master.paginated`
  q-path (was price-ASC). Category browse demotes implausible/accessory rows
  in SQL + budget-band ordering; explicit `price_asc` preserved. Strict
  price filters already returned 422 — verified incl. boundaries
  (₹5,000 in / ₹5,001 out / ₹4,999 empty, parametrized across 27 categories).
- **Ranking**: budget-band value instead of cheapest-first (log-softened with
  no budget; explicit "cheap" still cheapest-leaning); use-case gates with
  tiers pass > unknown > below (coding ≥8GB RAM, ≥Core i3/Ryzen 3-class CPU,
  SSD vs eMMC; photography requires camera evidence), evidence in
  `use_case_gate` + reason; colour-variant dedupe in shortlists.
- **Brand/INR**: `normalize_brand` at classification (Dell-Inspiron→Dell,
  HP2000-→HP), junk facets hidden (Great/Best/…), Indian grouping
  `format_inr` (₹24,990, no `.00`) with historical-price labelling.
- **Guest chat 401**: intended design — guest mode is a per-browser device
  credential (`X-ShopSmart-Guest`, frontend already sends it); sign-in only
  for cloud memory. Auth not weakened. Clearer contract: detail text,
  `X-ShopSmart-Auth` header, `/api/config` exposes `guest_header`,
  `guest_credential`, `sign_in_required_for`.
- **Headers/cache**: nosniff, frame DENY + CSP `default-src 'none'` on
  `/api/*`+`/health`, Referrer/Permissions/HSTS; short public cache only for
  categories/datasets/config, `no-store` for chat/workspace/compare. CORS
  was already strict.

## Chatbot upgrade (deterministic logic/prompt/eval — no model training)

- Gibberish/vague → one localized clarification (en/hi/te/hinglish) with
  example choices, no guessed search; contextual follow-ups untouched.
- Hinglish aliases/detection extended (`ke liye/wala/batao/achha/kaunsa/
  kuch bhi`; "60 hazaar ke andar" parses as budget).
- Existing intent routing, preference memory, catalog-only grounding,
  historical-price labelling, no fabricated specs/reviews, and
  Groq-unavailable fallback verified by eval rather than rewritten.
- Eval (deterministic, in new tests, all passing): normal coding, ambiguous,
  gibberish, Hinglish, Hindi, Telugu, impossible budget (₹100 iPhone → 0
  results, no invention), follow-up compare, preference change, new-chat
  clean, accessory-trap chat, camera evidence, prompt injection,
  Groq-unavailable fallback. Promptfoo config fixed (guest header,
  `language: auto`, 4 new cases) but **not run** (needs local server +
  promptfoo install). **Live Groq not run.**

## Frontend fixes

Already OK in V4 (verified, unchanged): Auto/English/हिन्दी/తెలుగు/Hinglish
selector persisted + sent; prefs edit → brief panel; new chat resets
messages/selection; clarification chips + budget slider; no client
cheapest-first re-sort; no `innerHTML`.

- 401 chat/compare no longer a dead end: status/detail surfaced, message +
  shortlist kept, "Sign in to continue" + "Browse the catalog instead" CTAs.
- Cold-start waking states (health >4s, chat >6s). INR `₹60,000.00`→`₹60,000`.
  Brand display normalization. Compare verdict / clarification rendered if
  backend sends them (never fabricated client-side). Price input validation
  (₹1–₹99,99,999). Deep links `?q=` (prefill, no auto-send),
  `?category=<valid>`. Backend-unavailable retry guidance.
- SEO: canonical, robots meta, OG, Twitter card, JSON-LD; new
  `public/robots.txt`, `sitemap.xml`, branded noindex `404.html`.
- New `frontend/vercel.json`: CSP, nosniff, frame DENY, Referrer/Permissions
  policies; `/assets/*` immutable 1y; `index.html` must-revalidate.
  Assumes Vercel root = `frontend/`; CSP `connect-src https:` deliberately
  permissive until API/Auth origins are pinned.
- All 9/10/11px text raised to 12px floor (17 occurrences).

## Files changed

Modified: `backend/{auth,main,master,product_search,retrieval,
session_security,shopping,taxonomy,v3}.py`, `frontend/{app.js,index.html,
package.json,shopping-ui.js,style.css}`, `promptfooconfig.yaml`
(15 files, +238/−58).
New: `backend/identity.py`, `tests/test_audit_gaps_v4.py`,
`scripts/audit_27_categories.py`, `docs/AUDIT_27_CATEGORIES_2026-12-30.md`,
`docs/FIX_REPORT_2026-12-30.md`, `docs/PROMOTION_CHECKLIST.md`,
`frontend/vercel.json`, `frontend/public/{404.html,robots.txt,sitemap.xml}`,
`frontend/tests/frontend-guards.test.mjs`.

## Remaining gaps / blockers

- Taxonomy/brand normalization takes effect only on re-migrate/import
  against the staging DB at promotion; query-time guards already work on
  existing rows without DB writes.
- Data quality itself (₹1/₹99 placeholder prices, rotated specs, stub
  categories, `Other` 1,128, missing specs, raw spec keys) is flagged/
  demoted, not cleaned — needs a catalog repair pass (`scripts/
  repair_catalog_quality.py` exists; not run).
- Retailer offers / permitted reviews still 0 (known limitation; rights
  blocker). Semantic test needs optional deps for full green.
- Not run: promptfoo, live Groq, Lighthouse, real-device, signed-in E2E,
  live header/404 verification (needs staging deploy). Staging re-probe of
  fixed search/chat pending deploy.
- **Production is not fixed.** Nothing here is deployed or pushed.

---

## Fix pass for final-verification gaps (2026-12-30, local only — not deployed)

Code fixes for the six gaps above, in the local worktree only. No push,
deploy, or DB write was made; stored catalog pollution is handled
query-time. Re-verify live after the next staging deploy.

1. **CORS** — `backend/main.py`: robust `FRONTEND_ORIGINS` parsing
   (comma/semicolon/space, quotes, trailing slash/path stripped,
   duplicates removed; wildcard/malformed entries dropped with a
   warning, never widened; `allow_credentials=False` unchanged).
   Known first-party origins (production
   `https://shopsmartai-app.vercel.app`, staging preview
   `https://shopsmartai-9bjr6qpen-sumer7.vercel.app`, localhost dev)
   are always allowed so a stale Render env cannot lock out the real
   frontend; allowed origins are logged at startup (no secrets).
   **User dashboard step — set on Render exactly:**
   `FRONTEND_ORIGINS=https://shopsmartai-app.vercel.app,https://shopsmartai-9bjr6qpen-sumer7.vercel.app,http://localhost:5173,http://127.0.0.1:5173`
   (update the preview origin when Vercel rotates it; new preview
   origins must be added there, they are not wildcard-matched).
2. **Duplicate colour variants** — expanded colour/finish vocabulary
   (Awesome Navy/Iceblue, Blazing Black, Mint Green, …), spec-aware
   variant signature (RAM/storage/size kept separate), one slot in
   search, category browse, chat shortlist and best picks, with
   `variant_options`/`variant_colours`/`variant_count` kept and shown
   on cards. Price differences between colour rows no longer split
   the slot.
3. **"iPhone 15 case"** — explicit accessory queries search across
   stored categories by accessory identity + exact device
   compatibility (case/cover/back-cover wording; iPhone 15 Pro and
   charger cases excluded; the phone itself never returned), show
   results without a budget question, and offer broader accessory
   alternatives on an honest empty.
4. **"good camera" priority** — camera/battery/display/performance
   priorities captured (EN + Hinglish/Hindi) into conversation state
   and `criteria.priorities` (not SQL attribute filters), shown as
   filter chips, used in ranking feature profiles, and explained per
   product (`priority_evidence` + reason text, recorded values only).
5. **Category-browse pollution** — strict browse now applies the
   identity guard query-time (power bank out of Smartphones, AC
   remote holder/remote out of Appliances, shoe liners out of
   Footwear, face masks out of Fashion Accessories, organizer out of
   Headphones, PC case fan out of Sports & Fitness), dedupes colour
   variants (Lava/smartwatch pairs), demotes ₹1–₹5 placeholder prices
   in every category and obsolete Atom/Celeron/Pentium laptops in
   default (recommended) browse, and reports the strict browsable
   total (`/api/categories` remains the stored count; facets expose
   both `count` and `stored_count`). Explicit `price_asc` keeps price
   order after the same identity quarantine + dedupe. Quarantined
   rows stay findable by explicit search for what they actually are,
   with data-quality flags (including `model='iPhone 12'`-style
   compatibility-model pollution). No DB write; catalog repair /
   re-migration is still the durable cleanup.
6. **Condition unknown vs new** — excluding refurbished no longer
   claims verified new anywhere (constraints, best picks, product
   records, cards/details): `condition: unknown` +
   "Condition unknown — not verified new" unless a recorded condition
   exists; only explicit "new only" requires verified new.

Tests: backend baseline 223 passed / 1 failed (pre-existing missing
`numpy` in the venv) / 1 skipped → after: 245 passed / same 1 failed /
1 skipped (22 new regression tests in
`tests/test_staging_gaps_2026_12_30.py`, live-like fixtures with
simulated stored pollution). Frontend 16 → 17 tests passed,
`npm run check` and `npm run build` pass.

Remaining blockers: deploy + live re-verification (incl. full
27-category audit), Render `FRONTEND_ORIGINS` value above, Vercel
preview verification, catalog repair/re-migration for stored data,
retailer authorization. First strict browse of a large category
(e.g. Laptops, 17k rows) pays a one-off identity scan (~2 s
synthetic); results are cached 45 s like facets.

---

## Perf P1 + accessory ranking fix pass (2026-12-30, local only)

See "Perf P1 + accessory ranking fix pass" in
`docs/STAGING_VERIFICATION_2026-12-30.md` for root cause, measured
before/after timings (synthetic 17k-laptop fixture,
`scripts/perf_profile.py`), deploy/verify steps and remaining risks.
Summary: light candidate pools + shared/coalesced/bounded caches +
heavy-work gate, identity fast paths, accessory-fallback SQL
prefilter, Postgres connection pool, startup cache warm-up, slow-op
timing logs + `/health` cache stats; accessory sub-type ranking
(cases above lens/screen protectors in chat/search/best picks);
Lava A2 colour dedupe and lip-colour Footwear quarantine. Backend
254 passed / 1 pre-existing `numpy` failure / 1 skipped; frontend 17
passed. Not pushed/deployed; no DB write.

---

## PR #8 remaining-gaps fix pass (2026-12-30, local only)

See "PR #8 remaining-gaps fix pass" in
`docs/STAGING_VERIFICATION_2026-12-30.md`. Summary: (1) Case-Mania
brand prefix no longer classifies a tempered-glass protector as a
case, and exact accessory sub-type filtering now applies end-to-end
(shared pool/search/chat/count/facets, legacy search, best picks),
with an honest mismatch label only when no exact sub-type exists;
(2) Lava A2 Dark Blue/Blue pair collapses to one slot with variant
colours (connector stopwords in variant_key, spec-format
normalization, guarded generic-descriptor near-merge); (3) cache-key
canonicalization so semantically identical recommend/pool criteria
share one computation (cold distinct queries unchanged; perf profile
shows no regression). Backend 268 passed / 1 pre-existing `numpy`
failure; frontend 17 passed. Not pushed/deployed; no DB write.
