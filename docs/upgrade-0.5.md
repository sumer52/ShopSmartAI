# ShopSmart AI v0.5 — intelligent catalog upgrade

## Scope and evidence

This is an upgrade to the existing private ShopSmart AI project, not a disconnected demo. It retains the petrol/amber branding, account authentication, guest workspace, saved products and separate web research flow from v0.4. It adds a normalized database-driven shopping path. The full catalog was migrated and tested locally in both SQLite and PostgreSQL. The additive production Neon migration is now verified; Render and Vercel deployment and live workflow verification follow separately.

### Dataset integrity

The available input is the prior MVP archive's `catalog/products.jsonl` and `catalog/sources.json`. Original CSV/ZIP files are **not** available in the workspace. The Kaggle slugs, account handles, edition dates and licenses are carried over from the retained manifest, not independently authenticated raw source metadata. The original exact display titles, original raw row counts and most filenames are not recoverable from that archive. The prior laptop importer explicitly identifies `laptops_cleaned.csv`; other filenames remain unknown. No data has been manufactured to compensate.

The complete current report is [catalog-audit.json](catalog-audit.json): it lists exact retained slugs/URLs, account handles, licenses, snapshot dates, known filenames, import dates, imported record counts, brand labels and evidence, complete category/subcategory/type distribution, attribute coverage, and source quality flags. Titles can contain explicit facts that are extracted and marked as **title** evidence; original structured columns take precedence unless demonstrably inconsistent. Unknown and implausible values are not normalized into valid specifications. Source title/column conflicts enter the review queue. Values with explicit units are standardized, and originals are retained.

| Dataset slug (Kaggle account / dataset) | Records | Recorded license |
|---|---:|---|
| vibishjoe/2026-laptop-prices-and-specifications-in16k-items | 16,903 | MIT |
| promptcloud/flipkart-products-dataset | 6,697 | CC0 1.0 |
| shrutiambekar/smartphone-specifications-and-prices-in-india | 1,020 | CC0 1.0 |
| shivamb/fashion-clothing-products-catalog | 11,778 | CC0 1.0 |
| sanskar21072005/amazon-best-sellers-2025 | 99 | CC0 1.0 |
| prothomeshmistry/amazon-electronics-and-accessories-2025 | 9,153 | MIT |
| Total | 45,650 | |

All six are retained as separately attributable source records; identical normalized name/currency identities are deduplicated for search/shortlists, not physically deleted from source data. Brands can be source-provided or explicitly title-prefix-derived; a derived title prefix is not authenticated manufacturer verification. The classification review queue records products requiring human classification or conflict review. Product type is inferred from explicit title patterns and source category, and those classifications are heuristic, not guaranteed ground truth.

No retained source has review counts, images, enumerated variants, or original prices. The system stores these fields for future source imports; their current absence is displayed honestly. Recorded product URLs may be historical and are not verified live purchase links. Historical availability is never presented as current stock. All retained prices are INR; the API supports separately filtering other explicit ISO currencies, and the current shopping chat defaults to INR. The source archive includes incomplete and sometimes inconsistent laptop fields, which are screened and flagged rather than guessed.

## Architecture

```
Retained source records / administrator-mapped future CSV
    -> source metadata + validation + idempotent identity
    -> existing products table (raw normalized source payload)
    -> normalized master classifications, attribute evidence, offers and reviews
    -> indexed FTS + structured filters / dynamic facets / price range
    -> mandatory budget, currency, brand, attribute and model matching
    -> deduplication and confidence-weighted ranking
    -> up to five cards, comparison, evidence-grounded conclusion
    -> optional refinements + persistent session memory
```

### Schema

See [master_schema.sql](../backend/master_schema.sql) for the exact DDL. It adds foreign-key relations and indexes, without dropping existing tables.

- `datasets`, `product_sources`, `import_logs`: dataset identity, provenance and import audit.
- `departments`, `categories`, `subcategories`, `brands`, `product_classifications`: hierarchical selection and product type, brand evidence and duplicate identity.
- `products` (existing), `product_variants`, `product_images`, `product_offers`, `product_reviews`: original catalog payload, documented variants/images, historical prices, links, ratings and review counts.
- `attribute_definitions`, `category_attributes`, `product_attribute_values`: variable product attributes with normalized numeric values, units, original values and source evidence.
- `user_preferences`, `chat_sessions`, `recommendation_history`, `comparison_history`: authenticated-owner scoped or opaque guest session memory. Existing verified account workspace tables are retained.
- `classification_review_queue`, `master_schema_version`: uncertainty and migration gating.
- PostgreSQL GIN full-text index, SQLite FTS5 index, category/type/brand, price/currency, attribute value/number and provenance indexes. Broad browsing uses database-level pagination; facets use grouped SQL when no name query is active. Exact model searches retain strict numeric identifiers. A bounded set of result payloads is read for spelling fallback rather than materializing the entire catalog. Facets have a short in-process cache, invalidated on import.

## API reference

The full machine-readable contract is [openapi.json](openapi.json), generated from FastAPI. Interactive docs are `/docs` on the running backend. Routes:

| Method and path | Purpose |
|---|---|
| GET /api/categories | Actual category IDs, departments and counts |
| GET /api/categories/{id}/subcategories | Category/product-type tree |
| GET /api/categories/{id}/attributes | Only observed category attribute options |
| GET /api/brands | Documented brands for selected scope |
| GET /api/products | Backward-compatible product array, paginated |
| GET /api/products/{id} | Source-grounded universal product detail |
| GET /api/products/filters | Dynamic brand/type/attribute facets, counts and ranges |
| GET /api/products/price-range | Observed range and count with min/max filters |
| GET /api/products/search | Full-text + strict matching, paginated items/total |
| POST /api/recommendations | Mandatory filters, ranking, up to 5 and comparison |
| POST /api/compare | 2–5 distinct actual product IDs, dynamic rows |
| POST /api/chat | Session-based shopping intent, budget/refine actions and recommendations |
| GET /api/datasets | Retained source metadata and statistics |
| POST /api/datasets/import | Administrator-only validated mapped import, at most 5,000 rows |
| GET /api/datasets/statistics | Per-dataset and aggregate catalog coverage |

Query filters include `category`, `subcategory`, `product_type`, `brand`, `currency`, `q`, `min_price`, `max_price`, `min_rating` and JSON-encoded `attributes`. For example:
```json
{"category":"Footwear","currency":"INR","product_type":"Running Shoes","brand":"Puma","min_price":500,"max_price":2500,"attributes":{"colour":"black"}}
```
Numeric attributes support `{"min":16,"max":32}` and exact string values, and multiselect values are accepted as arrays. Missing mandatory attributes do not pass the filter. Options are based on real data; large option lists are capped at 200 values with the observed distinct count in attribute facets. Narrow by category/type/query to see the relevant options.

Budget chat actions use the server response `session_id`, e.g.
```json
{"message":"Apply budget","session_id":"<server-issued UUID>","action":{"type":"budget","min_price":500,"max_price":2000}}
```
The same session supports optional `refine` and `reset_filters` actions and natural follow-ups. Non-English/explicit web research continue to have the legacy route; the new 110-conversation evaluation covers English catalog shopping. Live Groq and Neon Auth are not required for deterministic shopping or local tests.

## Ranking logic

1. Filter category/type, exact model identifiers, currency, min and max price, brand, rating threshold and requested attributes.
2. Rank **eligible** rows, remove repeated normalized title/currency identities and return up to five. There is no fake padding. Initial weights: requirement match 35%, source rating/review evidence 25%, documented value proxy 25%, recorded feature evidence 15%.
3. Rating confidence: `c = n/(n+50)` with recorded review count `n`; missing count uses a small 0.02 confidence. Bayesian rating = `c*r+(1-c)*mean` for a recorded rating. Rating contribution is dampened by confidence; missing rating adds no positive evidence. No review count is fabricated.
4. Relative affordability = `1 - (price-min)/(max-min)` within same-currency eligible group, or 1 for equal prices. Value proxy = 65% affordability + 35% rating evidence; this is not verified value-for-money, product quality or performance. Feature score uses coverage and explicit documented use-case matches. Budget/value or rating priority adjusts weights; all mandatory criteria still apply. Label claims are limited to the shortlist with evidence; a reliable value winner is withheld if reviews are missing.
5. Comparison only uses recorded fields; missing values remain "Not recorded." The user sees price/rating evidence, differences, limitations, source and a simple conclusion.

The ranking is transparent and deterministic rather than a trained collaborative-filtering model. The optional sentence-transformers/FAISS/Meilisearch experiment from v0.4 remains a lab, not a running production service. No redundant UI frameworks were forced into production.

## Testing

- 48 automated unit/API tests (including existing 36 regression tests) cover exact matching, data integrity, import authorization/idempotency, mandatory filters, missing information, rating confidence, session isolation and comparison.
- 110 production-shaped catalog conversations: 22 product requests × five interaction styles, including slider, written ranges, brand, refinement, and memory/compare/show-more/budget change. See [shopping-evaluation.json](shopping-evaluation.json).
- Browser smoke via Playwright checks actual dual budget controls, dynamic count, Apply, card recommendations, save/manual comparison, automatic comparison and mobile navigation at 360, 390, 768 and 1024 px. Local browser tests use a disposable fixture catalog; the conversation evaluation uses the complete real archive with source categories verified against production.
- PostgreSQL 16 isolated staging: import all 45,650 source rows, apply additive master migration, validate counts, paginated search and brand-selected chatbot results. CI additionally contains a disposable PostgreSQL integration smoke.
- Production database verification passed separately; authenticated real-account OTP and live provider calls are not verified by the local tests.

## Safe release procedure

1. Keep the previous production deployments and schema available. Verify the current catalog count, schema, owner credentials, Neon storage allowance and backup/restore capability. Take a backup or verified staging branch. Do not put the owner DATABASE_URL in the app environment or source repo.
2. Test a staging PostgreSQL database using `python -m scripts.postgres_smoke --archive catalog/products.jsonl` only on an explicitly disposable local database. The script rejects nonlocal/production targets.
3. With the authorized database owner connection, run `python -m backend.master --allow-postgres` from the reviewed code. It uses additive DDL and an all-record transaction. The restricted runtime role must receive SELECT on normalized catalog tables and appropriate SELECT/INSERT/UPDATE on session/history tables. Do not grant general DDL or catalog write access to normal runtime. Keep the import endpoint disabled unless a specific trusted admin service is configured.
4. Verify `/health` returns master_catalog_ready true, catalog count matches, and run read-only sample catalog checks plus a guest recommendation/comparison. Only then merge to the auto-deploy branch and release Render/Vercel. Monitor error rate and database storage. Retain previous deployments for rollback.
5. For original raw field recovery, provide the six original Kaggle CSV/ZIP files and verified metadata. Import on staging using explicit column mapping; never change existing records based on inferred missing raw values. The mapped CSV importer can add new categories and attributes without rebuilding the frontend.


## Production database migration verification — 2026-12-27

- Original production catalog: 45,650 unchanged payloads, verified with matching digest before and after migration. Existing workspace and usage-table row counts unchanged.
- Corrected the Flipkart classifier to prioritize explicit source category evidence; Pet Supplies is distinct from human groceries. The 45,650 category digest matches production.
- Retained 6 datasets; 24 categories; 123 subcategories and product types; 1,472 recorded or explicitly title-derived brand labels; 250,623 attribute values; 9,218 rows with source rating evidence; 5,425 classification-review entries. No fabricated images, review counts or variants.
- All 48 unit/API tests and 110 shopping conversations passed with the corrected catalog. Full Neon staging and production relational counts and content checksums match. Schema marker: 1.5.
- A rollback branch was preserved before migration. New catalog tables were copied from verified Neon staging through an internal, expiring and catalog-only read role; this role was disabled afterward. No database credential was added to Vercel. The normal application database role retains read-only catalog access and can write shopping sessions.
- The live application deployment and end-to-end guest/authenticated provider checks are separate release steps; this report does not claim these have passed before they are observed.
