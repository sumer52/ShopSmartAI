# V3.2 verification — 2026-12-28
Development only; no production deployment or database write. Base candidate ac879256fa7ab7b302762b1dd1e1c8f954482d43; new candidate commit tracked by PR #3. Prior hosted regression/Postgres CI run 52220180658 succeeded with five viewport screenshots (artifact 18019478449), not evidence for new code.

| Area | Result | Evidence |
|---|---|---|
| Regression and adversarial suite | 88/88 local SQLite/unit/API tests passed | artifacts/test-results/v32-tests-final.log |
| Initial failure | first new suite 86/87; isolated footwear fixture had wrong source-category mapping; corrected fixture source and reran, not a changed expected filter | artifacts/test-results/v32-tests.log |
| Actual evidence rights | 311/311 actual restricted review bundles accessible only in research mode; 350 URL records across 311 products hidden by default; no individual reviews or photo bytes in recovered archive | artifacts/test-results/v32-actual-audit.json |
| Actual search | built catalog-trained 64-dimension LSA index for 45,650 core records, 18,000 terms; 30 queries, 29 nonempty, 144 results checked against actual database identity, budget, category, currency, explicit brand; zero violations | artifacts/test-results/v32-semantic-build.json; v32-actual-audit.json |
| Semantic search latency | 353.08 ms p95 local serial sample, not production load benchmark | v32-actual-audit.json |
| Quality suppression | 3 ambiguous RAM values removed on isolated SQLite copy; 0 after; original/repaired payload and queue hashes identical, 65,570 rows unchanged | v32-quality-before.json, v32-quality-repair.json, v32-quality-after.json, v32-quality-integrity.json |
| Security controls | default-deny rights, authenticated scoped erasure, no deleted session resurrection, atomic quota, issuer-key cache; local tests only | tests/test_v32.py and v32-tests-final.log |
| UI | optional catalog meaning search + signed-in deletion action; JavaScript syntax validated; browser path and live provider not verified locally | frontend/app.js; CI pending |

Reproduction: on a permitted isolated copy of the recovered archive, follow the builder `python -m scripts.build_semantic_index --help`, configure `SHOPSMART_SEMANTIC_INDEX`, then run `python -m scripts.verify_v32_actual`. The index is a trusted local operator artifact, not committed. Run `python -m scripts.repair_catalog_quality PATH` for dry run and `--apply-isolated-copy` only against a disposable copy. Review queue is intentionally retained. Actual review content and image URLs are not exported.
 
No human-labeled relevance set, actual voice microphone/provider verification, full visual search coverage, valid commercial review rights, broad official size charts, live sign-in, concurrent erasure, production load or deployment evidence. Strict feature matrix remains 4/40 = 10% VERIFIED; 88/88 unit/API tests is not equivalent to 100% feature completion. Release decision: **NO-GO**.

Hosted V3.2 CI run 52225356954 initially failed its PostgreSQL assertion on an existing empty-dict session. The follow-up checks explicit existence (`is not None`), adds signed-token erasure/other-account retention assertions, and exercises the meaning-based browser flow with clearly isolated synthetic fixtures. See v32-postgres-initial-failure.log.
