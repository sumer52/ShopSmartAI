# ShopSmart AI V5 — Intelligent Multi-Retailer Shopping Assistant (2026-12-30)

Branch `fix/audit-gaps-v4`, PR #6. **Not deployed, no DB writes, no paid
services, no external accounts/keys, no scraping/CAPTCHA/auth bypass.**
Foundations + measured metrics: `docs/LOGICAL_INTELLIGENCE_AUDIT_2026-12-30.md`,
`docs/CONVERSATION_METRICS_2026-12-30.md`. Architecture preserved:
FastAPI/Neon/Groq/Vite/Neon Auth/Render/Vercel/GitHub; modular services
(intent, state, UI decision, retailer adapters, offers/matching, ranking,
review, price, validation). Migrations: none in this phase (additive-only
rule; catalog migration plan + rollback in
`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`, owner-approval gated).

## Six-stage workflow

Ask → Understand → Search retailers → Smart Filter → Instant Result
(best 1–2) → Optional Secure Pay: **disabled/planned** until authorized
payment integration; no stored credentials, no automatic orders
(`retailers.workflow_status()`).

## Per-feature status (exactly one status each)

| Feature | Status |
|---|---|
| Structured query understanding (category/brand/budget/priorities/condition, mandatory vs optional, deterministic validation, LLM cannot override) | Implemented+verified |
| Intent routing (18 intents, multi-intent, multilingual) | Implemented+verified |
| Conversation state + references + no repeated questions | Implemented+verified |
| Dynamic UI decision engine (validated ui_plan backend↔frontend) | Implemented+verified |
| Category schemas/filters (27) + identity validator | Implemented+verified |
| Recommendation pipeline (mandatory before ranking, guardrails) | Implemented+verified |
| Best Overall + Best Value focused picks (`best_picks.select_best`, wired into chat response with source attribution) | Implemented+verified |
| Universal product identity + variant matching (`offers.py`, zero incorrect merges in suite) | Implemented+verified |
| Retailer adapter interface/registry/retry/rate-limit/circuit-breaker/outage partial results | Implemented+verified |
| Live retailer offers (Amazon/Flipkart/Myntra/AJIO/Croma/Reliance Digital/Meesho/Tata CLiQ) | Blocked by external data or authorization |
| Review intelligence (indicators only, never definitive "fake"; current state "Insufficient review evidence.") | Implemented+verified |
| Price intelligence (freshness, total cost w/ known delivery, price-per-unit, discount sanity, stale detection) | Implemented+verified |
| Cross-retailer price comparison / price history / alerts | Blocked by external data or authorization |
| Comparison (side-by-side, diffs, missing-spec, mobile sticky/scroll) | Implemented+verified |
| Wishlist/recently viewed/preference memory with controls/trade-offs/gift | Implemented+verified |
| Voice / image search (genuinely backend-supported) | Implemented not fully verified |
| True token streaming | Not implemented |
| Secure Pay | Not implemented |
| Playwright E2E / real-device verification | Implemented not fully verified |

## Retailer status

Historical Catalog: **active_historical_only** (only active adapter,
labelled historical, freshness=historical, purchase link only if verified).
Amazon, Flipkart, Myntra, AJIO, Croma, Reliance Digital, Meesho, Tata CLiQ:
**blocked_by_authorization**, disabled, config env names only (no values
read; a present key would not equal authorization), `search()` raises
structured `AdapterBlockedError` — never simulated offers. Authorized
APIs/feeds only when sonu approves accounts/keys per retailer.

## Tests (actual)

Backend 223 passed / 1 pre-existing failure (numpy semantic) / 1 skipped
(Playwright) / 1,129 subtests (baseline 178/1/451). Conversation corpus
648 cases, 158 multi-turn, 27 journeys; intent 117/117, budget 63/63,
fabricated/budget/brand/repeated/UI/leakage all 0. V5 retailer suite
25/25 (blocked adapters, outage partial+retry, variant merge/non-merge,
GTIN check digit, structured query, best picks, review indicators, stale
price, pay disabled). Frontend 16/16 + check + build. Promptfoo 28/30 on
local fixture server. Security: guardrails strip fabricated/violating
products pre-render; auth unchanged; guest/session barriers tested.
Performance: no new network calls; deterministic local logic.

## Stack decision table

| Item | Decision | Reason / what was done |
|---|---|---|
| Pydantic | Adopt now | Structured intent/state/ui_plan schemas, validated contract |
| FastAPI | Adopt now (existing) | Backend unchanged in kind |
| AG-UI | Adopt now (pattern) | Typed component events in ui_plan; no dependency |
| Guardrails AI | Reference | Guardrail-style validation implemented in code + harness assertions; no runtime dep |
| Promptfoo | Adopt now | +17 cases, actually run locally 28/30 |
| Playwright | Adopt now (spec) | E2E spec written, not run (install deferred) |
| LangGraph | Reference | State-machine pattern in plain deterministic code |
| Pydantic AI | Reference | Structured-decision pattern; deterministic classifier instead |
| Mem0 | Reference | Preference-memory model with user control, session-scoped |
| LibreChat / Assistant UI / AI Elements | Reference | UX/component behavior patterns in vanilla JS |
| Microsoft Recommenders | Reference | Ranking/value/diversity patterns |
| Sentence Transformers / pgvector | Reference | Semantic retrieval design only; embeddings infra deferred |
| Vercel AI SDK / shadcn/ui / Motion (React) | Defer Phase-2 | React rewrite risks V4/promotion; needs migration + approval |
| LangGraph/Mem0/pgvector/Langfuse/Guardrails runtime deps | Defer Phase-2 | Hosting/keys/cost, no measured benefit for deterministic catalog flow |

## Limitations

0 retailer offers, 0 authorized reviews — architecture only until
authorized feeds exist. Not deployed; staging verification after PR #6
deploy. All-record catalog manifest needs staging export approval.
Timeout config not enforced around injected sync callables. Variant
merging conservative. Voice/image quality not device-tested.
