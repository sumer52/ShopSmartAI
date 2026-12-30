# ShopSmart AI — Logical Intelligence, Conversational UX & Dynamic UI Audit (2026-12-30)

Branch `fix/audit-gaps-v4`, PR https://github.com/sumer52/ShopSmartAI/pull/6
(into `shopsmart-v4-advisor`). **Not deployed. No production/staging DB
writes, no secrets, no paid services.** Public site remains old `main`;
staging still runs the pre-fix build. Companions:
`docs/FIX_REPORT_2026-12-30.md` (prior audit-gap fixes),
`docs/AUDIT_27_CATEGORIES_2026-12-30.md`,
`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`,
`docs/CONVERSATION_METRICS_2026-12-30.md` (generated, measured),
`docs/V5_COMPLETION_REPORT_2026-12-30.md` (multi-retailer status + stack table).
Evidence: user-supplied 27-category inventory CSV + audit MD (45,650 staging
rows, 218 stratified title samples) — claims verified against code/fixtures
where feasible; never claimed manual verification of all records.

## Measured results (actual, local deterministic run)

| Check | Baseline | After |
|---|---|---|
| Backend `pytest tests -q` (/tmp/ssvenv) | 178 passed, 1 failed (pre-existing numpy), 451 subtests | **223 passed, 1 failed (same numpy), 1 skipped (Playwright not installed), 1,129 subtests** |
| Conversation corpus | — | 648 cases: 117 intent + 56 identity + 451 chat turns + 12 ui-plan + 12 product-validation; **158 multi-turn, 27 category journeys**, 219 conversations |
| Frontend `npm test` / check / build | 5/5, pass, pass | **16/16, pass, pass** (main JS 90.55 kB gzip 30.36) |
| Intent accuracy | — | **117/117 (100%)**, target ≥95% PASS |
| Budget extraction | 8/10 checks | **63/63 (100%)**, target ≥98% PASS |
| Ordinary-phrase routing | 18/27 | **26/27 via chat, 27/27 classify** (bare "other" only) |
| Multilingual/edge routing | 6/18 | **18/18** |
| Budget routing checks | 8/10 | **9/10** (reversed range now clarifies/preserves instead of echoing reversed pair) |
| Fabricated / strict-budget / brand-exclusion / repeated-question / invalid-UI / leakage | — | **0 / 0 / 0 / 0 / 0 of 451 / 0** |
| Promptfoo (local fixture server, npx 0.128.0) | config only | **28/30**; 2 failures pre-existing cases vs fixtures; all 17 new cases pass. Not a production-catalog eval |

Method: fixture catalog in temp SQLite, GROQ key blanked, no live API calls.
Mobile/desktop: CSS breakpoint audit (720/600/390/360px) + frontend unit
tests only — **no real device/browser verification**; Playwright spec written
(`tests/e2e/test_conversation_ui_playwright.py`) but not run (not installed).

## Confirmed issues → root cause → fix (severity)

P1: brand exclusion inverted ("HP nahi chahiye" returned only HP; 2-letter
brands filtered, negation ignored) → fixed EN/Hinglish/Hindi/Telugu.
P1: accessory routing (iPhone 15 case / phone charger / Redmi Watch strap /
laptop backpack / monitor headphone out → device category; shoe liners →
Footwear; smart watch → Watches) → accessory-identity overrides in
`intent.py`/`shopping.py`/`identity.py`.
P1: spec-as-budget ("under 8 GB RAM" → ₹8) → unit-aware parser (GB/TB/mAh/
Hz/inch/kg/ml/MP/years/model numbers) in intent + shopping.
P1: ambiguous budget silently picked ₹5,000 → clarification with both
options, budget unchanged. Reversed range raised → clarification, prior
budget preserved.
P1: condition exclusion missing ("not refurbished" returned refurbished
phone) → `exclude_condition` parsed/persisted, enforced in `master.where`
SQL + guardrail; "refurbished ok" removes it.
P1: feature-word category hijack ("Samsung phone … good camera" →
Cameras) → bare camera feature no longer beats explicit device.
P1: catalog identity leakage (AC remote holder as Air Conditioner, Apple
Pencil as Stationery, Calvin Klein Jeans backpack as Jeans, laptops in
Computer Accessories, Garmin in Fashion Accessories, lapdesk as Sofas,
monitor as Headphones, printer+warranty as Protection Plans, PC case fan +
Realme phones in Sports & Fitness, batteries/capture card in Toys & Games,
Mac Mini/Sony Alpha in Other, soundbar as Computer Accessories, headphone
splitter as Headphones, AC remote as Appliance) → primary-item identity
validator (`identity.primary_identity`): actual product vs compatible
device/included accessory/brand word/use case/feature; bundles retained
(TV+remote, laptop+bag, smartwatch+strap, tablet+pen, earbuds+case); no
blanket keyword rejects; wired into taxonomy classify + retrieval
`is_catalog_item` so search/recommend/compare/chat pools all benefit.
Prior narrow watch-band fix (branch `audit/catalog-identity-20261230`,
9dd1241) not present locally; superseded by this guard, not duplicated.
P2: forced shopping flow (general knowledge → product prompt) → honest
general fallback, no cards. References reran search ("the second one",
"that Nike one", "दोनों compare करो", invalid ordinal) → resolved from
displayed products; invalid ordinal clarifies. Correction/feedback ("not
this", "wrong, I said shoes", "too expensive") → acknowledged, category
switch preserves budget, cheaper caps below reference. Removing constraints
broken ("remove brand filter" set brand="Filter") → fixed. Brand conflict
("only Samsung, no Samsung") → clarification. Unknown item / no-match →
names conflicting constraints, relaxation only user-approved, mandatory
never silently relaxed.
P2: spec/data anomalies — rotated smartphone columns (battery=6.7,
display="50 MP", camera="Android 13"), Lenovo 1TB title vs 512GB
normalized, nailpaint 222,000 ml, ten ₹1 records, rating 9.5 out of range
→ `spec_anomalies`/`validate_product` quarantine as unknown, never
guess-corrected/repriced. Missing brand (6,362) / rating (36,432) / review
count (all) = unknown, not zero.
P2 frontend: random "From the catalog" cards + 3 API calls on greeting
(**removed** with CSS); stale/duplicate quick replies on every historical
message → latest-only, deduped; 401 sign-in CTA unreachable on stream path
→ status propagated; auto-scroll hijack → near-bottom only + jump button;
dead/mislabelled buttons (comparison add/remove, motion toggle, alert());
invisible select-to-buy behind modal; duplicate verdict; aria-live
re-announcing whole list → dedicated announcer; composer locked while
generating → editable.

## New intelligence

- `backend/intent.py`: 18-intent multi-intent deterministic classifier
  (greeting…unsupported), EN/Hindi/Telugu/Hinglish/Romanized Telugu/mixed,
  budget/brand/reference extraction, Pydantic-validated output. LLM never
  overrides explicit constraints; unvalidated LLM output cannot control UI.
- `backend/conversation_state.py`: partial updates, category switch
  preserves budget/language/exclusions, drops incompatible attrs,
  asked-question tracking (no repeats), reference resolution.
- `backend/ui_plan.py`: centralized dynamic UI decision engine, 14 typed
  components, Pydantic schema (AG-UI-style), builder+validator rules
  (no cards for greetings, no slider if budget known, comparison ≥2 valid
  distinct, no empty/duplicate, contextual quick replies ≤4). Every chat
  response carries validated `ui_plan` + `intents`; frontend renders only
  from validated plan (client re-validates, strips commerce components for
  greeting/general even if backend sent them), legacy fallback.
- Guardrails before render: fabricated IDs stripped, catalog
  name/price/category/brand override response copies, category/budget/
  brand/exclusion/condition violators stripped (`guardrail_removed`).
- `backend/category_schemas.py`: all 27 categories, subtypes, mandatory/
  optional attrs, data-supported filters only (laptop≠smartphone≠clothing/
  footwear/appliances), follow-ups, comparison attrs, price floors,
  identity rules; six zero-normalized-attr categories (Automotive, Baby
  Care, Services & Plans, Sports & Fitness, Tools & Hardware, Toys &
  Games) + Other marked `supported=False` with explicit attribute
  contracts. `validate_product`, `comparison_compatible`.
- Clarification only when material; direct results when enough info;
  trade-offs, value ranking, diversity, gift/recipient, suitability via
  existing ranking + V5 best picks (see V5 report). Preference memory is
  session-scoped with user view/edit/clear + consent checkbox.
- Frontend UX: stop/regenerate/edit-resend/history/wishlist/recently
  viewed/copy/skeleton/error-retry preserving message/responsive
  comparison/a11y; voice + image search genuinely backend-supported, kept.
  **No true token streaming** (backend NDJSON status+final); honest status
  UI, no fake typewriter.

## Category results

27/27 schemas; identity fixtures 56/56; manifest sample (218 audit titles):
43 candidate reclassifications, 18 uncertain review-queue, 157 unchanged,
11 price/spec flagged — sample-specific, **not** an all-record manifest
(local sqlite is 0 bytes; all-record run needs owner-approved read-only
staging export; script ready: `scripts/catalog_change_manifest.py`).
Repeated fingerprints: 1,965 rows — dedupe rule (variant vs duplicate) in
manifest doc. Migration: additive, backup/rollback + owner-approval gate
documented there; **no production data change without separate approval**.

## Before → after examples

- "iPhone 15 case" → Smartphones ✗ → Computer Accessories ✓
- "Under 8 GB RAM" → budget ₹8 ✗ → spec bound, no budget ✓
- "Under 5000 or 10000" → silently ₹5,000 ✗ → "Did you mean under ₹5,000
  or under ₹10,000?" ✓
- "HP nahi chahiye" → only HP ✗ → HP excluded ✓
- "Best Samsung phone under ₹20,000 with good camera and battery, not
  refurbished" → Cameras + refurbished phone ✗ → Smartphones, Samsung,
  strict ₹20,000, camera/battery priorities, refurbished excluded ✓
- "what is the capital of France" → product prompt ✗ → general answer
  path, no cards/slider ✓
- Greeting → catalog cards ✗ → plain greeting ✓

## Modified files (this phase, on top of prior PR #6 snapshot)

New backend: `intent.py`, `conversation_state.py`, `ui_plan.py`,
`category_schemas.py`, `retailers.py`, `offers.py`, `best_picks.py`
(`identity.py` from prior phase, extended). Modified: `shopping.py`,
`advisor.py`, `taxonomy.py`, `retrieval.py`, `master.py` (condition
filter), frontend `app.js`/`shopping-ui.js`/`style.css`/`index.html`,
`promptfooconfig.yaml`. New tests/scripts/docs: `tests/
test_conversation_intelligence.py`, `tests/conversation_intelligence_
cases.json`, `tests/test_v5_retailers.py`, `tests/e2e/
test_conversation_ui_playwright.py`, `frontend/tests/ui-plan.test.mjs`,
`scripts/conversation_metrics.py`, `scripts/catalog_change_manifest.py`,
this report + metrics/manifest/V5 docs. Full `git status` in PR update.

## Limitations / blockers

Not deployed; staging verification pending deploy of PR #6 branch.
All-record catalog manifest blocked on staging export approval. 0 retailer
offers / 0 authorized reviews (V5 report). Playwright/device/Lighthouse/
signed-in E2E/live Groq not run. Semantic test needs optional numpy.
Camera ₹1,000 floor flags cheap genuine CCTV as uncertain. Variant
merging conservative (recall sacrificed for zero incorrect merges).
