# V3.2 evidence matrix (2026-12-28)
Scope: 31 requested V3 features and nine release-critical areas (40 rows). Verified indicates the stated acceptance scope, not production readiness. Exact candidate revision is identified by PR #3 and its associated Actions run; the file cannot embed its own commit hash. Test logs are in artifacts/test-results. Local tests use actual data where specified; browser/unit fixtures are isolated.
| ID | Feature | Status | Evidence / changed files / criteria / limitation |
|---|---|---|---|
| 1 | Intent detection | PARTIALLY VERIFIED | v32-acceptance-summary.json / backend/shopping.py; vocabulary and exact category tests; unrestricted model intent not verified |
| 2 | Multi-turn memory | PARTIALLY VERIFIED | v32-conversation-transcripts.json.gz.b64; conversation cases; session persistence and follow-ups, not live account context |
| 3 | Multilingual | PARTIALLY VERIFIED | 5 language/input groups incl. Romanized Telugu; v3.py; not unrestricted translation |
| 4 | Non-repeated questions | PARTIALLY VERIFIED | budget follow-ups/regression, no full arbitrary context evaluation |
| 5 | Category switching | PARTIALLY VERIFIED | acceptance-initial-failure.json retained; final 115/115, corrected exact multiword categories; local only |
| 6 | Natural-language filtering | PARTIALLY VERIFIED | 107 catalog regression, negative filters/budget tests; no exhaustive utterance coverage |
| 7 | Shopping for others | PARTIALLY VERIFIED | test_v3.py gift/recipient flow, real regression; not inferred demographic suitability |
| 8 | Quick replies | PARTIALLY VERIFIED | old browser fixture CI and new script |
| 9 | Colour picker | PARTIALLY VERIFIED | fixture UI/API filtering, current browser CI pending |
| 10 | Size selector | PARTIALLY VERIFIED | fixture UI/API filtering, unknown sizes excluded |
| 11 | Multi-brand selection/exclusion | PARTIALLY VERIFIED | actual catalog and fixture membership checks, brand ambiguity edge cases remain |
| 12 | Dynamic attribute chips | PARTIALLY VERIFIED | facets and fixture UI; source schema missingness |
| 13 | Image carousel | PARTIALLY VERIFIED | 21 genuine JPEGs read/decoded and attached to 7 product IDs, frontend controls; hosted browser regression passed on 36e1346; broader coverage pending |
| 14 | Sorting and filtering | PARTIALLY VERIFIED | test_v3.py / real strict filters; all frontend transitions not yet verified |
| 15 | Visual search | PARTIALLY VERIFIED | v32-real-media-tests.json 21 genuine image queries, exact-source product match and impossible-budget no matches; RGB/grid descriptors, not semantic index |
| 16 | Voice | PARTIALLY VERIFIED | test_voice_hardening.py 5 new validation/contract tests; MediaRecorder fallback passed synthetic Chromium microphone/disabled-provider check (CI 52235674130); physical mic/provider unverified |
| 17 | Complementary bundles | PARTIALLY VERIFIED | real combined-budget regression, compatibility not guaranteed |
| 18 | Gift finder | PARTIALLY VERIFIED | real gift conversation, data limitations |
| 19 | Similar finder | PARTIALLY VERIFIED | fixture and real related query; subjective relevance labels missing |
| 20 | Alternatives | PARTIALLY VERIFIED | <= budget and cheaper prices verified; relevance labels missing |
| 21 | Personalization | PARTIALLY VERIFIED | explicit save consent, signed mock auth, no verified live auth |
| 22 | Review summary | BLOCKED | deployment rights missing; recovered 311/311 real aggregate bundles checked locally under opt-in, zero isolated individual reviews; see v32-actual-audit.json |
| 23 | Compatibility | BLOCKED | verified manufacturer data missing; conservative unknown or listing claim |
| 24 | Size assistance | PARTIALLY VERIFIED | v32-real-media-tests.json 3 official adult UK brand-guide links, exact and adjacent points; not SKU fit |
| 25 | Pros/cons | PARTIALLY VERIFIED | source fields/evidence; broad human judgment absent |
| 26 | Match scoring | PARTIALLY VERIFIED | deterministic weights and breakdown, manually labeled relevance missing |
| 27 | Budget optimization | PARTIALLY VERIFIED | constraint tests, human quality labels absent |
| 28 | Trade-offs | PARTIALLY VERIFIED | documented values, missing specs unknown |
| 29 | Shortlist | PARTIALLY VERIFIED | fixture UI/account isolation; live auth pending |
| 30 | Recently viewed | PARTIALLY VERIFIED | old fixture UI, current CI pending |
| 31 | Multi-product shopping | PARTIALLY VERIFIED | combined-budget genuine catalog test, compatibility and real buying absent |
| 32 | Source media API, decoded bytes and exact-source search | VERIFIED | local v32-real-media-tests.json 21/21 actual source assets and zero-budget rejection; exact limited corpus scope |
| 33 | Official brand guide numerical lookup | VERIFIED | local v32-real-media-tests.json 3/3 actual linked records, exact and adjacent published sizes |
| 34 | Stored-ID comparison accuracy | VERIFIED | v32-comparisons.json 30/30 actual source record ID/price/spec checks, scoped to tested comparisons |
| 35 | Actual local catalog performance baseline | VERIFIED | v32-performance.json 144/144 HTTP, search and recommendation p95 targets at concurrency 1/4/8 |
| 36 | Dataset original provenance, URL validity and rights | PARTIALLY VERIFIED | catalog-audit.json, staging-manifest, six retained archives, source original CSV and URL validity incomplete |
| 37 | Full semantic/vector search and arbitrary model intent | PARTIALLY VERIFIED | catalog-trained LSA index (45,650 IDs, 64 dimensions), 30 real queries, 144 strict-filter-valid results; lacks human relevance judgments, neural multilingual model and deployed index |
| 38 | Release-grade security and auth | PARTIALLY VERIFIED | unit/API upload/ownership/rate/metrics, evidence rights gate, atomic session/quota operations, account-scoped erase; staging role grant audit corrected; live auth, adversarial concurrent erasure and full security review pending |
| 39 | Frontend chat streaming / history / edit / stop | PARTIALLY VERIFIED | app.js/main.py, unit stream/delete; NDJSON status/final only; V3.2 CI run 52235084519 passed on 36e1346; voice candidate CI 52235674130 also passed |
| 40 | Production deployment and monitoring | BLOCKED | no production deployment, process-only metrics, no production smoke; NO-GO |

4/40 = 10% VERIFIED under these deliberately strict, scoped feature-level rows. This is not the unit/API test pass rate. Four chatbot modes have local real catalog or fixture tests (Quick, Guided, Compare, Advisor); all PARTIALLY VERIFIED pending full live/UI release gate. See DEFINITION_OF_DONE.md for criteria and KNOWN_LIMITATIONS.md for blockers.

V3.3 security checkpoint: row 38 remains PARTIALLY VERIFIED (98/98 local unit/API, new guest isolation and stale-generation rejection); rows 2 and 39 remain PARTIALLY VERIFIED. Hosted PostgreSQL concurrency and live identity verification remain distinct release gates. See SECURITY_AUDIT.md and tests/test_session_security_v33.py. V3.2 recommendation counts are not proof of relevance: inspection of actual transcripts revealed accessory and office supplies incorrectly classified as primary devices, footwear and furniture. Do not treat prior filter-pass rates as category accuracy.

V3.3 catalogue checkpoint: rows 6, 19, 20, 25–28, 36–37 remain PARTIALLY VERIFIED. The 45,650-record isolated catalogue refresh preserves raw payload bytes and source counts; 536 conflicting colour values removed only from normalized searchable attributes; 12/12 targeted query constraint checks and zero previously observed title contradiction patterns. This is not independently judged semantic relevance. The human-review packet is explicitly unlabeled. Full prior conversation output title checks identified 20 additional contradictory occurrences despite the 115/115 filter pass; the observed issues are fixed in this candidate; final full rerun 115/115, 30/30 comparisons, 511 product occurrences and zero observed contradictions. Row 38 updated: security-only GitHub Actions run 52296368370 passed both the real PostgreSQL service integration and browser regression jobs; staging epoch grants verified. Live identity/public deployment and full security review remain pending. Row 40 BLOCKED. No additional rows promoted to VERIFIED. Latest tested application 25b526ea8084246389cce895a1f055cf36300b55, CI 52299053701 both jobs passed; local performance 144/144, worst p95 1,317.23ms search / 2,205.69ms recommendation. Evidence: V33_VERIFICATION.md, artifacts/verification-report.json. Verification date 2026-12-28.

V3.4 checkpoint (2026-12-28): row 13 PARTIALLY VERIFIED — 70/70 actual photo API/attachment checks, staging 70 associations / 56 distinct photos / 10 catalogue products. Row 15 PARTIALLY VERIFIED — exact source 70/70, held-out legacy top 1 14/56 and top 5 50/56; CLIP local inference tests passed after user-approved telemetry-disabled and kernel network-denied execution; 70/70 exact source, held-out top 1 17/56 and top 5 53/56, 0.60 threshold; no broad-corpus or deployed verification. Row 16 PARTIALLY VERIFIED — actual local speech-model tests, English stronger than Hindi/Telugu; compressed duration safeguards and confirmation tested; live mic unverified. Row 22 BLOCKED — zero rights-cleared individual reviews; no restricted reviews imported. Row 24 PARTIALLY VERIFIED — 219/219 chart reference/midpoint cases across ten chart-linked products, two brands, footwear and clothing. Row 32 remains VERIFIED only for narrow real-source serving/exact-source matching; row 33 stays VERIFIED only for narrow numeric lookup. No feature promoted to VERIFIED by this checkpoint; 4/40 (10%) and NO-GO production release gate remain. See docs/V34_MEDIA_VERIFICATION.md and artifacts/test-results/v34-*.
