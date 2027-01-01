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
Known actual false recommendations were found during the first, second and fourth passes; targeted recommendation artifacts are retained. The third-pass 115/115 conversation and 30/30 comparison constraint results did not detect remaining title errors. A separate title-pattern regression found 20 contradictory product occurrences; the code was corrected for phone holsters, computer peripherals, and rice grain versus processed rice products. The post-correction rerun passed 115/115 conversations and 30/30 comparisons, with 115/115 expected category and budget extraction. The separate known-title pattern audit checked 511 returned product occurrences and found zero of the recorded contradictions. This is not a subjective relevance metric. The second-pass unit failure (two model-only phone titles rejected) was corrected through stronger explicit model recognition, no changed expectations. Final 107/107 isolated unit/API tests passed; 12/12 targeted real-data recommendation constraint checks; zero documented contradictory-title matches. Tablet and book queries with no qualifying records correctly return zero results. No inference of subjective product relevance or broader title accuracy is made.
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


## Final application revision evidence
Tested code revision: 25b526ea8084246389cce895a1f055cf36300b55, GitHub Actions run **52299053701** both jobs success (unit/API, frontend build, Chromium workflow, disposable real PostgreSQL service integration). Screenshots artifact 18052425847 includes 360×800, 390×844, 768×1024, 1366×768, 1920×1080 and desktop journey views. These are isolated fixtures, not public deployment proof.
- 115/115 multi-turn real catalogue cases and 30/30 actual stored-ID comparisons. Evidence `v33-acceptance-summary.json`, `v33-conversation-cases.json`, `v33-comparison-cases.json`, `v33-comparisons.json`. Full transcripts `v33-conversation-transcripts.json.gz.b64`; base64-decode then gunzip, original SHA-256 in `v33-transcript-sha256.txt`.
- Previous title failure: `v33-pre-final-title-audit.json` (20 occurrences); final `v33-final-title-audit.json` (0 out of 511 occurrences). Reproduce: `python -m scripts.check_v33_conversation_titles <decoded-transcripts> <report>`. This rule-based regression only covers observed contradiction patterns, not independently graded relevance.
- Local 144/144 successful HTTP requests, worst p95 search 1317.23ms, recommendations 2205.69ms. See `v33-performance.json`, docs/PERFORMANCE_REPORT.md. First overlapping benchmark was aborted; only independent final run is reported.
- GitHub source branch update only. Main unchanged and staging taxonomy reclassification/production smoke not done. All four shopping modes remain partially verified across the project, no new VERIFIED broad rows. Verified feature percentage 4/40 = 10%; test pass rate is not feature verification.
