# ShopSmart AI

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
