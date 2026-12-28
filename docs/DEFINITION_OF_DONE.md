# Evidence-based definition of done
Date: 2026-12-28. No production release until P0/P1 acceptance and critical security/UI/deployment gates pass. Statuses: NOT STARTED, IN PROGRESS, IMPLEMENTED, PARTIALLY VERIFIED, VERIFIED, FAILED, BLOCKED. Only VERIFIED counts as verified completion. Fixtures test behavior, never genuine products. Real data and production verification are distinct. Retain failed results.
- Catalog: identified sources/author/license/original files, import logs, before-after counts, duplicates, currencies, missing values, category distribution, source-to-DB comparison, validated media and purchase URLs.
- Conversation: >=100 actual-catalog multi-turn cases, >=95% intent, >=98% budget extraction, 100% strict requirement preservation, no repeated known questions or incorrect refs, no user leakage.
- Recommendation: zero manufactured products/specs/rating/link or mandatory filter violations; manually judged Precision@5 >=0.80, Recall@5 where complete, NDCG@5.
- Comparison: >=30 source-validated cases; missing values remain unknown; correct price and specs.
- Failure: invalid/empty/conflicting requests, DB/service failure, network/invalid image, no silent relaxation.
- Browser: actual Playwright journeys, 360×800/390×844/768×1024/1366×768/1920×1080 screenshots and no overflow/errors, auth/real microphone/accessibility where applicable.
- API/database: real catalog, migrations, auth, ownership, persistence, validated schemas and routes.
- Security: no exposed active secrets or unresolved high/critical release blockers, test injection, upload, auth/rate control; full dependency scan.
- Performance: measured realistic workloads and concurrency; p95 search <2s, recommendation <5s, first feedback <1s, error <1%; p50/p95/p99/CPU/RSS/DB/provider latency.
- Deployment: exact commit, build, public URLs, auth, DB, health, production critical journeys, rollback. No mock or local-only substitute.
