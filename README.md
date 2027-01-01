# ShopSmart AI

A multilingual conversational shopping advisor that uses available catalog evidence to help users discover, filter and compare products.

[Project case study](https://sumer-ai-engineering-lab.vercel.app/projects/shopsmart/) · [Developer portfolio](https://sumer-ai-engineering-lab.vercel.app/)

## Project snapshot

| Area | Overview |
| --- | --- |
| **Engineering focus** | Intent and preference tracking, catalog-grounded retrieval, strict filters, product comparison, responsive shopping workflows, and explicit evidence boundaries. |
| **Technology stack** | Python, FastAPI, JavaScript/Vite, Neon PostgreSQL, Groq, Tailwind CSS and Neon Auth. |
| **Current scope** | Promoted to production on owner approval 2027-01-01. Historical dataset prices are not current retail offers, and authorized retailer review evidence remains outstanding. |

**Explore the repository:** [Backend](backend/) · [Frontend](frontend/) · [Catalog](catalog/) · [Tests](tests/) · [Technical notes](docs/)

> Documentation and source manifest review only. Existing test results and deployment links are historical evidence; production promotion approved by owner 2027-01-01.


## Latest release — production

ShopSmart AI is an independent, evidence-grounded conversational shopping advisor. It helps users understand products, filter by strict requirements, compare catalog records and make informed buying decisions. Historical dataset prices are **not live retailer prices**.

| Environment | Status |
| --- | --- |
| [Vercel staging preview](https://shopsmartai-9bjr6qpen-sumer7.vercel.app/) | Staging preview |
| [Render staging health](https://shopsmartai-v4-staging.onrender.com/health) | Backend v0.7.6; verified database connection |
| [Public application](https://shopsmartai-app.vercel.app/) | Production release |
| [Development branch](https://github.com/sumer52/ShopSmartAI/tree/shopsmart-v4-advisor) | V4.8 implementation and verification evidence |

### What V4.8 includes

- Conversational intent routing, contextual preferences, product terminology, category discovery, strict budget/brand filtering, comparison, price freshness and purchase assistance using available catalog evidence. Simple conversational replies do not need product cards.
- English, Hindi, Hinglish, Telugu and Romanized Telugu knowledge-question handling; staged Groq-backed reasoning with deterministic catalog constraints and safe fallback.
- PostgreSQL catalog retrieval, structured filters, full-text and fuzzy search; configurable use-case-oriented ranking. Authorized retailer offer/review import interfaces and conservative review-confidence weighting exist, but production review evidence is not yet available.
- Responsive shopping desk with conversation tools, quick prompts, compact mobile composer, side-by-side comparisons, accessible interactive controls and purchase-confirmation UI. External purchase links require validated offers; no orders are placed.
- Original CSS design system, existing Motion mini transitions, Lucide icons, Tailwind and Fontsource typography. Automatic/Full/Balanced/Reduced motion settings respect device capability and reduced-motion preferences. No additional runtime dependency, continuous mobile animation or WebGL requirement.

### Catalog and data integrity

| Data | Verified count / status |
| --- | ---: |
| Existing historical Kaggle catalog records | 45,650 |
| Smartphone records in the existing catalog | 1,408 |
| Laptop records in the existing catalog | 17,031 |
| Categories returned by the staged API | 27 |
| Separately stored historical Flipkart variants | 3,417 (2,825 smartphones; 592 laptops) |
| Licensed attributed image evidence records | 70 |
| Factual size-chart references | 10 |
| Authorized live retailer offers | 0 |
| Authorized product-linked individual reviews | 0 |

The historical Flipkart archive carries an uploader CC0 declaration; this does not establish current retailer authorization, live prices, merchant inventory or permission for unrelated content. Archived variants are separate from the active catalog. There is a 6,583-record gap against the 10,000 historical-variant target, and the authorized live feed target has not been met. No synthetic products, invented reviews or fabricated current offers are used. See [historical import audit](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V45_ARCHIVE_IMPORT.json), [source audit](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/flipkart-source-audit.json) and [release gate](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V45_RELEASE_GATE.md).

### Review intelligence and authorization

The product-linked review summary/credibility pipeline uses conservative duplication and incentive cues, auditable evidence and a bounded ranking adjustment. Missing review coverage must be reported as insufficient evidence. An authorized source must explicitly permit storage and display, supply retailer product and review IDs, source URL, authorization reference and exact product/offer mapping. Research review corpora are not customer reviews for this catalog.

Approved feeds can be validated in isolation with `scripts/import_authorized_offers.py` and `scripts/import_authorized_reviews.py`. For reviews, after authorization and matching offers are verified:

```sh
python -m scripts.import_authorized_reviews authorized_reviews.jsonl --confirm-review-authorization
```

Review research evaluation: a product/reviewer/exact-text-disjoint historical Amazon proxy-label benchmark (5,734 training, 2,665 calibration, 4,711 held-out) yielded ROC AUC 0.7626; at the calibration-selected 0.74 threshold, precision 93.45%, recall 18.57%, false-positive rate 3.90%. These are **offline proxy-label results**, not real Flipkart manipulation-detection accuracy. No fitted research classifier or raw research review text is shipped. See [held-out evaluation](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V48_REVIEW_HOLDOUT.json).

### Verification evidence (30 December 2026 IST)

| Check | Actual result |
| --- | --- |
| [V4.8 GitHub Actions run](https://github.com/sumer52/ShopSmartAI/actions/runs/52615791462) | Regression and PostgreSQL integration jobs passed; 142 unit tests; nine comparison viewports |
| Render staging integration | 13/13 live assertions passed, including multilingual Groq behavior |
| Vercel staging | Health and categories HTTP 200; anonymous workspace HTTP 401 as expected; authentication preflight HTTP 204 |
| Signed-in OTP/browser session | Not freshly verified for V4.8; no new account creation authorized |
| Accessibility | No axe violations on tested welcome screens; not a full WCAG certification |
| Matched Chromium lab LCP, before → after | Desktop 148 → 204 ms; throttled mobile 900 → 936 ms; landscape 912 → 960 ms |
| Matched Chromium lab CLS | Desktop 0.00261 → 0.00151; mobile and landscape 0 |
| Long-task blocking proxy | 0 in matched lab runs |
| Additional [Lighthouse audit](https://github.com/sumer52/ShopSmartAI/actions/runs/52618241599) | Cancelled; no final score, real-user INP, cross-browser or real-device certification claimed |

LCP did not improve in the matched lab; the measurements used catalog fixtures and are not live network or field Core Web Vitals. The existing 142-test suite is not a claim that 150 representative live conversations were executed. More detail: [V4.8 frontend, motion and performance evidence](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V48_PREMIUM_FRONTEND.md); [hosted Groq history](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V47_GROQ_LIVE.md); [V4 release gate](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V4_RELEASE_GATE.md).

### Deployment and safety

- Neon catalog 1.6 and the additive production preparation migration were previously rehearsed on isolated backup branches. Historical catalog data was preserved; the public application is still on its existing release. See [migration verification](https://github.com/sumer52/ShopSmartAI/blob/shopsmart-v4-advisor/docs/V45_PRODUCTION_MIGRATION.json). No new production migration is part of this documentation update.
- Keep `GROQ_API_KEY`, database credentials and authorization secrets server-side in environment settings. Never commit secrets. The staging Vercel frontend targets the isolated Render backend with same-origin API rewrites.
- **Do not promote this preview to the public domain.** Promotion requires a separately configured production build, successful live authenticated end-to-end verification, reviewed rollback plan and explicit approval.
- Remaining work: obtain explicit authorized retailer offer and individual review feeds; validate/import exact variants; improve domain-specific human-labeled credibility evaluation; then validate ranking with real matched review evidence; improve semantic and multilingual retrieval with measured tests; complete signed-in E2E, cross-browser, real-device and Lighthouse audits before promotion.

---

## Earlier release notes and development setup

Preference-led product discovery and comparison. FastAPI, Neon PostgreSQL, Neon Auth, Groq, Vite. This is a catalog-based shopping assistant, not a live price aggregator.

## Features
- 45,650 historical Kaggle catalog records in the archived MVP; category counts depend on the loaded catalog. See catalog/sources.json and catalog/LICENSES.md.
- Guided preference discovery, saved products, product comparison and evidence-based ranking.
- English, Hindi and Telugu chatbot responses; rule-based guest mode and signed-in Groq preference extraction.
- Neon managed email/password + email OTP verification. FastAPI validates signed JWTs; cloud workspaces keyed by verified subject. Guest history stays on the device.
- Free-tier AI limits: 40 requests/account/day and 400 total/day. Catalog fallback on Groq errors/limits. Do not put provider or database keys in frontend code.

## Development
```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m backend.import_kaggle --import-db # downloads source datasets; do not run against production by default
uvicorn backend.main:app --port 8000
cd frontend && npm ci && npm run dev
```
Frontend dev server proxies to local backend. For cloud build set VITE_API_BASE to HTTPS Render service URL. Backend uses DATABASE_URL from Neon, NEON_AUTH_BASE_URL and NEON_AUTH_JWKS_URL, GROQ_API_KEY, FRONTEND_ORIGINS. Build frontend with npm ci && npm run build. Add verified production frontend domain to Neon Auth trusted domains.
```sh
python -m unittest discover -s tests -v
```
Prices, ratings, brands and specifications are historical snapshots and may be incomplete. Category-specific thresholds are heuristics, not benchmarks. Email provider's shared SMTP is for development; configure custom SMTP before broad production launch. Do not publish a Groq API key or rely on free tier for a commercial SLA. Production uses a dedicated least-privilege database role: read-only catalog and read/write workspace and quota tables. Configure backups, monitoring, privacy policy and account lifecycle controls before a broad launch.

## Assistant v0.3 — conversational RAG
- Conversational intent routing for greetings, general questions, category browsing, requirements, exact model queries, follow-up comparisons and explicit web research.
- Hybrid retrieval uses a Postgres GIN full-text index over normalized catalog text plus structured budget/specification filters and exact model-name matching. This is retrieval-augmented generation, not vector embeddings. Groq receives only the retrieved candidate facts and selects a verified product ID and existing evidence fields; the server renders actual database names and prices.
- Tavily provides live web research only when explicitly requested. Sources are separately labeled and linked; web findings are not inserted into the catalog. Use a private server-only TAVILY_API_KEY. Configure WEB_DAILY_LIMIT and WEB_MONTHLY_LIMIT for the free plan; per-user and shared guest search limits apply.
- Signed-in users get private cloud memory. Limited guest AI uses a shared daily allowance; no paid services are required.
- To prepare the Postgres search index with a migration/owner role: CREATE INDEX IF NOT EXISTS products_search_fts ON public.products USING gin(to_tsvector('simple', search_text)); do not grant runtime DDL privileges.


## Assistant v0.4 — catalog quality and shopping workspace

- Product-name search supports spelling errors without altering numeric model identifiers; broad categories retain specific product types across questions.
- Compare requests preserve the selected product order and reject duplicate IDs.
- Redesigned responsive shopping assistant, catalog search dialog, brand assets and keyboard-accessible controls.
- `python scripts/audit_catalog.py catalog/products.jsonl` with the dev requirements validates the stored catalog. A local staging import can be evaluated using `python -m scripts.evaluate_catalog`.
- `python -m backend.import_kaggle --import-db` refuses PostgreSQL writes unless `--allow-postgres` is explicitly provided. Stage and validate the data before any production import.
- See [implementation details, verification and all 26 references](docs/upgrade-0.4.md). The optional semantic/search lab is not a production service.

## Assistant v0.5 — normalized master catalog

- The existing catalog and account tables remain intact. An additive master schema now provides department/category/subcategory/product type, brand evidence, source provenance, dynamic attributes with original values, offers, reviews, session preferences and histories.
- The current archive contains 45,650 real normalized product rows from six retained Kaggle sources. No image, size variant, review count, original price or current stock is fabricated.
- Chat requests use a server-issued session ID. Category → interactive two-handle budget → up to five ranked products → automatic comparison and optional refinements. Mandatory filters precede ranking.
- The catalog exposes paginated, indexed full-text search, structured filters, details and source statistics. See [API reference](docs/openapi.json) and [implementation and rollout guide](docs/upgrade-0.5.md).
- [Full catalog audit](docs/catalog-audit.json) contains all source slugs, category/subcategory/type counts, brand lists, attribute distribution, coverage and quality flags. [Conversation evaluation](docs/shopping-evaluation.json) documents the actual archived-catalog test scenarios.
- The new normalized schema works in SQLite and PostgreSQL. **Run its explicit owner-role migration before releasing the new backend to an existing PostgreSQL database; the runtime intentionally refuses startup against an unmigrated database.** Do not merge this upgrade into an auto-deploying production branch before migration and verification.
- For local use, copy the original normalized `catalog/products.jsonl` from the supplied archived MVP, or import licensed source data using the existing importer. On SQLite startup, FastAPI creates and populates the new schema from the existing records. The source catalog is excluded from Git to avoid redistributing unverified original file assets.
- To incrementally import new Kaggle CSV datasets, use `python -m scripts.import_dataset --help` or the administrator-only mapped-record import API. Set `CATALOG_IMPORT_TOKEN` only on the trusted backend if import is required; keep it unset in regular production.

## Assistant V3 / v0.6 — advanced shopping
- Four selectable modes (Quick, Guided, Compare, Advisor) with automatic intent routing.
- Catalog-grounded multilingual lexical intent, multi-brand and attribute filters, sorting, shortlist and recent views, bundle planning, product evidence tools and explicit unsupported-data states.
- Read the [V3 implementation, repository matrix and rollout report](docs/upgrade-v3.md), [API specification](docs/openapi.json) and [107-scenario real-catalog evaluation](docs/v3-evaluation.json).
- Run `python -m scripts.migrate_v3` locally. For PostgreSQL, run the owner-only migration on a staging branch first, then with explicit `--allow-postgres`. Grant the runtime only SELECT on evidence tables and SELECT/INSERT on bundles. Do not grant DDL or catalog writes.
- Browser voice depends on Web Speech API availability and provider permission. Visual similarity is disabled until genuine catalog images and embeddings exist. Historical data is never represented as a live offer.

### V3 evidence and external source staging
See [V3 verification and source import report](docs/upgrade-v3-verification.md) for the owner-only evidence importer, real-source dataset audit, migration, limitations and test results.

## V3.1 acceptance
See docs/DEFINITION_OF_DONE.md, DATASET_AUDIT.md, FEATURE_MATRIX.md, API_DOCUMENTATION.md, SECURITY_AUDIT.md, PERFORMANCE_REPORT.md, DEPLOYMENT_VERIFICATION.md and KNOWN_LIMITATIONS.md. Reproduce real evidence using catalog/evidence/README.md. Production NO-GO until gates pass.

### V3.2 optional meaning-based catalog search
Install `pip install -r requirements-semantic.txt`, set an explicit isolated `SQLITE_FILE`, then run `python -m scripts.build_semantic_index --help` and build the local index. Set `SHOPSMART_SEMANTIC_INDEX` to its trusted operator-owned path. Search method appears in catalog browsing when the server reports the index configured. Mandatory structured criteria remain authoritative. Index includes only the six retained core sources, not the noncommercial mirror. The separate research flag defaults false and must not be enabled on public servers. See docs/V32_VERIFICATION.md for evidence and the current NO-GO gate.

### V3.3 candidate upgrade
The normalized catalogue schema version is now **1.6**. Back up the database, test the deterministic refresh on a disposable staging copy, then use the existing owner migration command `python -m backend.master --force --allow-postgres` only against the explicitly selected approved PostgreSQL target. Apply `backend/migrations/v33_workspace_epochs.sql` as the database owner before serving V3.3; the runtime may select, insert and update the epoch table, never delete it. Rebuild the optional semantic index against the reclassified catalogue. Rollback: coordinate the application rollback with an owner-run reclassification from the previous code revision or a tested catalogue-only restore; merely reverting code does not undo changed classifications. Retain workspace epoch markers and never restore over new customer records. Guest clients must use the refreshed frontend; old UUID-only guest session IDs are no longer valid credentials. Signed mutations require the current workspace generation after reload. Production release remains NO-GO; see docs/V33_VERIFICATION.md.

### V3.4 media checkpoint
See [media verification](docs/V34_MEDIA_VERIFICATION.md) for the isolated actual-catalog evidence and optional CPU-only visual/speech model setup, exact source matching and known gaps. The optional neural visual model passed narrow, network-denied isolated source tests, but is not cleared for production deployment; reviews remain unavailable without proven content rights.

### V3.5 premium frontend candidate

See [design system](frontend/DESIGN.md) and [frontend verification / release gate](docs/V35_FRONTEND_VERIFICATION.md). The frontend uses a low-overhead CSS ambient system, native galleries, Motion mini, and a licensed catalog-photo section. Run `npm run check` and `npm run build`, then `python -m scripts.browser_smoke` to test the built frontend. Deploy frontend and V3 backend together only after the release gate passes.
