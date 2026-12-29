# V4.5 staged evidence upgrade
- Run the owner migrations `v4_retailer.sql`, `v45_review_rank.sql`, and `v45_historical_archive.sql` in order; grant the app role SELECT only on the precomputed summary and archive tables. Do not grant access to contract review text.
- Historical imports are separately staged, not live offers or verified links: run `python -m scripts.import_historical_flipkart --phones <archive> --laptops <archive> --output <validated.json> --apply --confirm-source-rights --allow-postgres` only with the source owner/license confirmed. Requires openpyxl for xlsx; no scraping. The source archival hashes and actual validation counts are in V45_ARCHIVE_IMPORT.json.
- Contract feeds must carry source authorization covering storage and display, exact retailer IDs and observation times. Product-matched review ingestion requires a recorded canonical product URL and exact offer/variant identity; raw review content is not sent to LLM or exposed in public summaries. Rank confidence discounts use duplication/incentive cues only, at least five reviews and a bounded discount. Current product-linked coverage is zero until authorized data exists.
- Labeled external stress test in V45_REVIEW_BENCHMARK.json assesses generated vs original text, not fraud. It did not show generated-text detection recall; no accuracy claim for manipulation. A product-grouped, human-labeled manipulation evaluation is still required.
- Documented use-case mapping and localized terminology do not imply embeddings or unrestricted multilingual LLM reasoning.
- Production migration: verify matching product payload fingerprints, backup branch readiness and rehearsal on an isolated clone; run the standard owner migration `python -m backend.master --allow-postgres` with the verified owner connection string. Verify schema version and counts, and do not switch production app paths until staging LLM and retailer evidence gates pass. Never promote the historical archive into active listings without variant reconciliation.

2026-12-29 execution: fresh production backup created. The direct PostgreSQL
network path was unavailable, so the verified catalog-only V1.6 delta was
prepared and applied with Neon HTTP SQL using `scripts/neon_v16_catalog_delta.py`.
The 62-statement atomic transaction was first tested on a clone of the
backup, then applied to production. All 16 table fingerprints matched V1.6
staging after both runs. Original product payloads and all user/session
tables were untouched. See V45_PRODUCTION_MIGRATION.json. Neither production
application deployment was promoted.
