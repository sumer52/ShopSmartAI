# ShopSmart AI V3.3 — evidence checkpoint (2026-12-28)

Release: **NO-GO**. Current changes are isolated on PR #3.

## Session security
- 98/98 local tests at security-only checkpoint bb79728c7751f0b882215da7b08d58101b3a0ed2.
- GitHub Actions run 52296368370: postgres-integration and regression jobs both succeeded, including Chromium workflow, frontend build and two-connection PostgreSQL erasure/write serialization.
- Staging additive epoch migration executed and privileges verified; 45,650 products unchanged; empty epoch table; application role SELECT/INSERT/UPDATE allowed, DELETE denied, catalog modification denied. Production unchanged.
- Actual externally hosted identity session, production authentication, public deployment and full backup erasure not verified.

## Data and recommendation relevance
Source: retained normalized Kaggle archive, 45,650 core products, six source datasets. Excluded 19,920 noncommercial mirror products and all restricted review/image links/bundles before local refresh. The original archive was not edited or published.
Five iterative migration passes preserved the same complete original payload SHA-256 (91ec3f836caa10d422d785230f54689e1e41e83bdf658bcab1c14308e395d03f), source counts, and foreign-key integrity. Original-to-final classification changes: 2,582 unique product category/type records changed (1,676 categories changed). Result: 27 populated categories, 1,523 recorded distinct brands, 53 populated attribute definitions and 250,391 attribute values. See v33-cumulative-taxonomy.json for complete distributions. Source colour contradictions (536) were quarantined from the normalized filter; raw source values remain intact.
Known actual false recommendations were found during the first, second and fourth passes; targeted recommendation artifacts are retained. The third-pass 115/115 conversation and 30/30 comparison constraint results did not detect remaining title errors. A separate title-pattern regression found 20 contradictory product occurrences; the code was corrected for phone holsters, computer peripherals, and rice grain versus processed rice products. The post-correction complete conversation rerun was in progress at this checkpoint. The second-pass unit failure (two model-only phone titles rejected) was corrected through stronger explicit model recognition, no changed expectations. Final 107/107 isolated unit/API tests passed; 12/12 targeted real-data recommendation constraint checks; zero documented contradictory-title matches. Tablet and book queries with no qualifying records correctly return zero results. No inference of subjective product relevance or broader title accuracy is made.
- Rule-driven disambiguation between phones/tablets/cameras, laptop accessories and peripherals, furniture/office supplies, watches/chargers/straps, footwear and incidentally mentioned flat objects. Rice grain is distinguished from rice flour, paste and puffed rice. Explicitly processed rice requests retain their search term.
- Specific book requests now require book product type. Unknown ambiguous items remain unclassified.
- Dedicated structured handset source rows with explicit small display and no Wi-Fi moved to feature-phone type, not smartphone type.
- No fabricated replacements, prices or attributes. Original source values unchanged.

## Reproducibility
- `python -m unittest discover -s tests -p 'test_*.py'`
- Restore original private archive and remove restricted mirror/evidence before testing. Set SQLITE_FILE to an explicit disposable core-only DB; `python -m scripts.verify_v33_taxonomy`. Optional BASELINE_TRANSCRIPTS points to the decoded V3.2 transcript file.
- `python -m scripts.audit_v33_cumulative <original-sqlite> <core-sqlite> artifacts/test-results/v33-cumulative-taxonomy.json` (read-only).
- `artifacts/test-results/v33-first-pass-*`, `v33-second-pass-*`, `v33-taxonomy-summary.json`, `v33-targeted-recommendations.json`, `v33-cumulative-taxonomy.json`, `v33-taxonomy-unit.log` and `v33-staging-epoch-grants.json`.
- `v33-human-review-packet.json` is an unlabeled, ID-sorted packet. Independent human judges must assign 0 (irrelevant), 1 (marginal), 2 (relevant), 3 (strong match). The scorer rejects missing grades; fixed-denominator Precision@5, returned-candidate-only NDCG@5, top relevance; recall unavailable. Zero labels assigned by this agent.
- `python -m scripts.score_human_relevance <reviewed-packet> artifacts/test-results/v33-targeted-recommendations.json --human-reviewer <reviewer-id>`. This is not a completed evaluation.

## Release gate
Local 1.6 refreshed catalog, not deployed. Hosted staging still has earlier 1.5 classifications; owner migration and vector index rebuild required. Satisfy live auth, deployment smoke, licensing, real review, photo and size coverage, performance remeasurement and independent relevance grading before release.
