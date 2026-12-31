# Chatbot Best-Experience Upgrades — 2026-12-31

Local implementation only. No push, deploy, database/production change, paid
service, scraping, or simulated retailer data. Historical catalog prices stay
labelled historical; every named retailer remains blocked by authorization.

## Summary by item

| # | Upgrade | Status | What shipped |
|---|---|---|---|
| 1 | Cross-session memory (budget/brand/size/use-case), visible edit/delete, consent | **Implemented** | Consent-gated memory in `backend/chatbot_experience.py` + `frontend/chatbot-experience.js`. Guest: local device storage (`ssProfile`, `ssWatches`). Signed-in: existing private workspace API (`/api/workspace` profile + new `watches` field; legacy profiles round-trip untouched, experience profiles are sanitized server-side). "Assistant memory" panel in the shopping brief shows each remembered row with Delete; My preferences edits budget/brand/size/use-case/priorities and the three consent toggles (memory, personal ranking, alerts). No consent ⇒ memory is not reused in new chats. |
| 2 | Clarification: one highest-value question, never repeat known | **Implemented** | `next_clarification` scores unknown fields category(100) > budget(90) > size(80, sized categories) > use-case(70) > brand(40), skipping known and already-asked fields. Wired into `conversation_state.next_clarification`, chat responses (`experience.next_clarification` with answer chips), and `POST /api/experience/clarification`. |
| 3 | Feedback thumbs + why-not, instant rerank, learn preference | **Implemented** | Thumbs up/down + bell on every product card. Down opens 8 why-not reasons (too expensive, wrong brand, missing feature, poor reviews, wrong size, style, already own, other); results rerank instantly in place with per-card reasons. Learned preferences persist only with memory consent, otherwise session-only and labelled as such. Backend twin: `POST /api/experience/feedback`. |
| 4 | Retailer adapter honest blocked status UI | **Implemented** (retailers themselves **blocked**) | "Retailer connections" panel lists Amazon, Flipkart, Myntra, AJIO, Croma, Reliance Digital, Meesho, Tata CLiQ as "Blocked — no authorized live feed" plus the historical catalog labelled not-live. Chat results carry the same blocked note. `GET /api/experience/retailers` (briefly cacheable). No offers are fetched, scraped or simulated. |
| 5 | Review intelligence: insufficient evidence | **Implemented** | Evidence gate: summaries need ≥5 permitted individual reviews from ≥2 sources per product; bundles alone never count. Below the gate, API returns `display_status: insufficient_evidence` + `evidence_gate`, and both review UIs suppress themes/sentiment and show the insufficient-evidence message. Raw extractive fields remain for audit/API compatibility. |
| 6 | Voice/image confidence, Hindi/Telugu | **Implemented** (provider confidence **partial**) | Voice: confidence bands high/medium/low/unknown (unknown when the provider reports none — never invented), Devanagari→Hindi, Telugu script/roman→Telugu, roman Hindi→Hinglish detection, number/brand mishearing warnings, alternatives (browser `maxAlternatives=3`), language auto-suggestion, confirmation always required before send. Server voice response now carries a `confidence` block. Image: per-card + top-level `visual_confidence` bands with close-alternative downgrade; exact-match is never claimed. |
| 7 | Personal ranking opt-in, explainable | **Implemented** | Off by default; requires memory consent + personal-ranking toggle. Bounded boost (cap ±30) from preferred/liked brand, remembered budget, size, use-case/priorities, past rejections; each moved card shows `personal_rank_reasons`; chat explains the mode. Mandatory filters still run first and are never overridden. |
| 8 | Eval corpus: 1000 deterministic scenarios + failure report | **Implemented** | `scripts/chatbot_eval.py` generates exactly 1000 seeded scenarios (10 areas × 100, Hindi/Telugu/Hinglish included) into `tests/eval/chatbot_scenarios_1000.jsonl`; `docs/CHATBOT_EVAL_2026-12-31.{md,json}` is the metrics/failure report. The eval caught two real alert bugs (out-of-stock and inactive watches alerting), both fixed with regression tests. Final run: **1000/1000 passed**. |
| 9 | Speed: streaming status, instant cache, token streaming if feasible | **Partial** (token streaming honestly **blocked**) | `/api/chat/stream` emits the first status before any catalog work and further honest progress statuses while the grounded pipeline runs in a worker; frontend shows an instant optimistic status on send. Catalog meta + retailer status render instantly from a local TTL cache, then refresh; status/retailer endpoints are briefly HTTP-cacheable; chat/workspace/prices remain `no-store`. Answer text is **not** token-streamed: it is rendered server-side from validated catalog records, and streaming ungrounded tokens could state prices/products that fail the guardrail. This is reported in every `experience.streaming` block (`token_streaming: false` + reason). |
| 10 | Proactive alerts: consent, local watch, price-drop/back-stock architecture | **Partial** (delivery **blocked** on authorized feed) | Opt-in watchlist (bell on cards, target price, remove in brief panel), stored guest-locally or in the signed-in workspace. `evaluate_watches` fires only on server-side authorized live offers; the HTTP endpoint deliberately accepts no client-supplied offers, so it can only report `blocked_no_authorized_feed` today. Inactive/paused and out-of-stock watches never alert. No fake notifications are sent or promised. |

## New API surface (stateless, no DB writes)

- `GET /api/experience/status`, `GET /api/experience/retailers`
- `POST /api/experience/clarification | feedback | personal-rank`
- `POST /api/experience/memory/summary | memory/merge | memory/delete`
- `POST /api/experience/confidence | watches/evaluate | review-evidence`
- Chat responses gain an additive `experience` block (memory summary, next
  clarification, feedback reasons, retailer blocked list, review-evidence
  gate, personal-ranking state, streaming honesty, alerts state).

## Files

- Backend: `backend/chatbot_experience.py` (new), `backend/experience_api.py`
  (new), wiring in `backend/main.py`, `backend/memory.py`,
  `backend/evidence.py`, `backend/v3_api.py`, `backend/conversation_state.py`.
- Frontend: `frontend/chatbot-experience.js` (new pure helpers),
  `frontend/app.js`, `frontend/index.html`, `frontend/style.css`,
  `frontend/icons.js` (thumbs/bell).
- Eval: `scripts/chatbot_eval.py`, `tests/eval/chatbot_scenarios_1000.jsonl`,
  `docs/CHATBOT_EVAL_2026-12-31.md`, `docs/CHATBOT_EVAL_2026-12-31.json`.
- Tests: `tests/test_chatbot_experience.py`,
  `tests/test_chatbot_eval_corpus.py`,
  `frontend/tests/chatbot-experience.test.mjs`.

## Verification (2026-12-31, local)

| Check | Result |
|---|---|
| Backend suite (`pytest tests --ignore=tests/e2e`) | **346 passed, 1 failed** of 347 collected (baseline collected 312; stated baseline 311). The one failure is pre-existing environment debt: `test_semantic_index_actual_training_on_isolated_fixtures` needs `numpy`, absent from `~/workspace/.venv-shopsmart` (optional semantic deps). Unrelated to this change. |
| New backend experience tests | 26 passed |
| Frontend suite (`npm test`) | **113/113 passed** (75 baseline + 38 new) |
| Frontend check + build | `npm run check` OK; `vite build` OK |
| Eval corpus | **1000/1000 passed**, 100/100 in each of 10 areas |
| Experience endpoints smoke (TestClient) | All 200; client-supplied "authorized live" offers correctly ignored → `blocked_no_authorized_feed`, zero alerts |

## Honest limits / next steps

- Retailer prices, stock, review feeds and alert delivery remain blocked
  until an authorized retailer API/feed agreement exists; the architecture
  (adapters, watch evaluation, evidence gate) is ready for that feed.
- Server transcription providers do not return confidence; band stays
  `unknown` there. Browser recognition confidence is used when present.
- Token streaming would require a grounded-token design (e.g. streaming only
  post-guardrail rendered text); not claimed here.
- Signed-in memory/alerts sync through the existing workspace payload; no new
  tables were created, so no migration is needed to ship this locally.
