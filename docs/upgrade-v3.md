# ShopSmart AI V3 / release 0.6.0
## Scope and acceptance
This is an additive upgrade of the deployed V0.5 project, not a separate mock website. It retains FastAPI, the normalized historical catalog, Neon Auth/workspaces, Groq/Tavily's separate explicit research path, and native Vite JS. No new hosting, model, paid services, live stock, or price APIs. Existing catalog provenance and model-identity guards stay intact.

**Status definitions:** T = implemented and tested locally/API or actual catalog, P = implemented but not fully verified (especially browser, unrestricted languages or account integration), B = blocked by absent evidence or external service, N = not implemented. Browser CI is a separate release gate; screenshot artifact is from the isolated smoke fixture rather than a claim that those fixtures are live offers.

| # | Feature | Status | Evidence / limitation |
|--:|---|---|---|
| 1 | Intent detection | T | Deterministic catalog taxonomy, recognized aliases, price and attribute extraction. Not unrestricted LLM understanding. |
| 2 | Multi-turn | T | Existing session ID, last IDs, filters, budget; actual-catalog multi-turn test. |
| 3 | Multilingual | P | 25 queries per EN/HI/TE/Hinglish supported and tested; lexical vocabulary and localized core replies, not unrestricted translation; product specs remain source language. |
| 4 | Smart follow-up | T | Guided budget and gift missing-field prompts. |
| 5 | Context switching | T | Stale brand/attributes reset; explicit same-budget request and recipient context retained. |
| 6 | Natural language filtering | T | Validated DB filters; missing explicit size/material yields no result. |
| 7 | Shopping for others | P | Recipient, age, occasion/use stored; no demographic suitability claims. Interest/category selection uses recorded products. |
| 8 | Quick replies | P | Contextual actions and catalog-dependent gift choices; browser verification pending CI. |
| 9 | Colour picker | P | Actual facet swatches and immediate filter actions; unknown mapping shown neutral/labelled; browser verification pending. |
| 10 | Size selector | P | Actual size and measurement-system facets; no assumed stock. |
| 11 | Multiple brands | T | Include/OR, exclude, multi-select controls; API and conversation tests. |
| 12 | Feature chips | P | Dynamic facet attributes; visual/browser verification pending. |
| 13 | Image carousel | B | URL-only carousel and expansion implemented, archive has zero images; missing data displayed honestly. |
| 14 | Sorting/filtering | T | Seven ranking/sort choices, two-handle count and validated ranges; browser gate. Rating sort uses Bayesian confidence. |
| 15 | Visual search | B | PNG/JPEG/WebP validation, <=2 MB / 16 MP, no storage or outbound transfer. No indexed product images/embeddings; explicit blocked result. |
| 16 | Voice | P | Browser speech UI EN-IN/HI-IN/TE-IN; review recognized text before submission; real microphone/browser service unverified. |
| 17 | Bundles | T | Actual products and bounded price-band search; one product per requested category, combined budget; accessory compatibility unknown. |
| 18 | Gift finder | T | Recipient/occasion/interest/budget remembered; no demographic inference. |
| 19 | Similar products | T | Same category/type; recorded attribute overlap and price distance, not image similarity. |
| 20 | Alternatives | T | Cheaper/higher-rated documented records; previous budget or item price cap. |
| 21 | Personalization | P | Explicit editable profile and preferences, use case and prior session; no automatic history mining or account E2E verification. |
| 22 | Review summarization | B | No review text or counts in archive. Returns recorded rating and explicit unavailable message. |
| 23 | Compatibility checker | B | Evidence table and lookup; exact known product IDs; unknown when no verified row. No manufacturer compatibility data. |
| 24 | Size assistance | B | Size and system displayed; no verified brand-size chart/measurement fit, so unknown. |
| 25 | Pros/cons | T | Source attribute facts and missing-data limitations; no fabricated review claims. |
| 26 | Match score | T | 35/25/25/15 documented ranking with confidence and explicit filters; relative, non-calibrated score. |
| 27 | Budget optimization | T | Price ordering, value proxy and bounded bundle allocation; not a global purchase optimization guarantee. |
| 28 | Trade-offs | T | Price delta and common documented specification differences, no speculative superiority. |
| 29 | Shortlist | P | Save/remove/reopen/clear/compare, existing private workspace/device storage; browser CI and signed-in E2E pending. |
| 30 | Recent views | P | Details view records history, clear/reopen; account workspace and device persistence, browser CI pending. |
| 31 | Multi-product | T | Validated 2–5 distinct categories, sum within cap, up to three alternatives; no purchasing or promised compatibility. |

Four modes: Quick (explicit quick may show ranked results without a stated budget); Guided (asks only missing budget); Compare (selected or latest shortlist, manual compare also preserved); Advisor (use/requirements, facts and price/spec differences). Each has API/actual-catalog checks. Auto selection is deterministic.

## Dataset integrity
45,650 existing products, 43,685 deduplicated product identities, 1,472 documented brand labels, 24 categories, 123 subcategories/types, 250,623 normalized attribute values, 9,218 recorded ratings. No review counts/text, images, variants, size charts, compatible accessory links, original prices or discounts in the retained archive.
The exact source slugs and retained counts (not the unverified full raw Kaggle counts):

| Source | Imported rows | Manifest license |
|---|---:|---|
| vibishjoe/2026-laptop-prices-and-specifications-in16k-items | 16,903 | MIT |
| promptcloud/flipkart-products-dataset | 6,697 | CC0 1.0 |
| shrutiambekar/smartphone-specifications-and-prices-in-india | 1,020 | CC0 1.0 |
| shivamb/fashion-clothing-products-catalog | 11,778 | CC0 1.0 |
| sanskar21072005/amazon-best-sellers-2025 | 99 | CC0 1.0 |
| prothomeshmistry/amazon-electronics-and-accessories-2025 | 9,153 | MIT |

Source URLs use https://www.kaggle.com/datasets/{slug}. Metadata is from the retained manifest; original CSVs and full titles/file lists not independently verified. See [catalog audit](catalog-audit.json), [sources](../catalog/sources.json) and [v0.5 architecture](upgrade-0.5.md). No product reimport or dataset redistribution was necessary.

## Database and API
Existing master schema is preserved. Additive [V3 schema](../backend/v3_schema.sql):
- `v3_schema_version(version)` marker.
- `product_visual_embeddings(product_id, model, embedding, source_url)` future evidence; empty.
- `product_compatibility(product_id, accessory_id, status, evidence)` explicit facts; empty.
- `product_size_charts(id, brand_id, category_id, chart, source_url)` future evidence; empty.
- `customer_review_texts(id, product_id, review_text, source_url)` with product index; empty.
- `product_bundles(id, session_id, products, total, currency, created_at)` references session.
- Existing `workspaces` owner-keyed JSON stores sessions/saved/profile/recent. No duplicate history tables. Existing user_preferences, chat_sessions, recommendation_history/comparison_history and attributes/variants/products/datasets continue to operate.

Owner-only migration: `python -m scripts.migrate_v3 --allow-postgres` on staged direct owner connection. Then grant only SELECT on v3_schema_version, product_visual_embeddings, product_compatibility, product_size_charts, customer_review_texts to runtime role; grant SELECT, INSERT on product_bundles. Runtime must not have catalog UPDATE or evidence INSERT. Production migration and deploy are separate from PR review. Existing data is unaffected.

[OpenAPI](openapi.json) / interactive FastAPI `/docs`: new `GET /api/v3/capabilities`, `POST /api/v3/related`, `GET /api/v3/products/{pid}/pros-cons`, `/reviews`, `/size`, `POST /api/v3/compatibility`, `/tradeoffs`, `/bundles`, `/image-search`. Existing endpoints remain. Chat adds `shopping_mode`, Hinglish, mode, bundle and tradeoff outputs. Search, facets, recommendations retain validated Criteria and add brands/exclude_brands/sort. Existing account workspace adds recent list. File request size and type are validated; no storage or remote vision call. Native DOM textContent handles source content, external image/link URLs require HTTPS, source strings are data not instructions. Browser voice uses supported browser's recognition service; no claim of offline recognition.

## 26 repository compatibility and license decisions
Sources: linked upstream README/license declarations reviewed; installed JS package metadata checked. Design guidance is not a code copy. No unnecessary React conversion or service deployment, no third-party model weights downloaded. The terms listed are upstream declarations, not legal advice.

| Repository | Upstream license | Use in ShopSmart |
|---|---|---|
| [anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/frontend-design) | Apache-2.0 for frontend-design skill | Design guidance: native, branded workflow |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | MIT | Design-system guidance from previous audit, retained |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | MIT | Restraint, actionable layout; guidance |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Apache-2.0 | Polish/audit guidance |
| [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) | MIT | UI/performance/accessibility guidance |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | MIT | Component and accessible dialog patterns; no React dependency |
| [DavidHDev/react-bits](https://github.com/DavidHDev/react-bits) | MIT + Commons Clause | Reference only; no component copied; React incompatible |
| [magicuidesign/magicui](https://github.com/magicuidesign/magicui) | MIT | Motion/interaction reference; no React dependency |
| [motiondivision/motion](https://github.com/motiondivision/motion) | MIT | Existing direct native animation runtime; reduced motion retained |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) | ISC | Direct; added mic/image/history icons |
| [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | MIT | Direct Vite utility plugin; responsive semantic CSS |
| [fontsource/fontsource](https://github.com/fontsource/fontsource) | MIT; Nunito Sans OFL-1.1 | Direct self-hosted typeface |
| [svg/svgo](https://github.com/svg/svgo) | MIT | Existing build-time optimized original brand SVG |
| [itgalaxy/favicons](https://github.com/itgalaxy/favicons) | MIT | Existing build-time favicons |
| [langchain-ai/langchain](https://github.com/langchain-ai/langchain) | MIT | Optional lab only; structured deterministic candidate workflow; no duplicate LLM framework |
| [huggingface/sentence-transformers](https://github.com/huggingface/sentence-transformers) | Apache-2.0 (model licenses separate) | Optional offline lab; no genuine images/model weights; production excluded |
| [rapidfuzz/RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) | MIT | Direct existing typo search guard |
| [meilisearch/meilisearch](https://github.com/meilisearch/meilisearch) | MIT core, separate enterprise terms | Optional lab; existing DB full-text is sufficient; no extra infrastructure |
| [recommenders-team/recommenders](https://github.com/recommenders-team/recommenders) | MIT | Evaluation/ranking concepts; no heavyweight framework |
| [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | BSD-3-Clause | Dev catalog integrity audit (retained) |
| [facebookresearch/faiss](https://github.com/facebookresearch/faiss) | MIT | Optional local vector lab, no production embeddings |
| [pydantic/pydantic](https://github.com/pydantic/pydantic) | MIT | Direct validated request models and bounded ranges |
| [assistant-ui/assistant-ui](https://github.com/assistant-ui/assistant-ui) | MIT | Chat UI reference; React incompatible, native implementation |
| [vercel/ai](https://github.com/vercel/ai) | Apache-2.0 | Typed transport/error state patterns; existing FastAPI/Groq client retained |
| [microsoft/playwright](https://github.com/microsoft/playwright) | Apache-2.0 | Dev tests; CI Chromium and screenshot artifact |
| [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | MIT | Updated declarative eval config; binary unavailable locally, V3 Promptfoo run not claimed |

## Test evidence and deployment
- 57 Python tests (48 retained + 9 V3 with multilingual subcases) pass.
- 110 actual archive regression conversations pass; 107 additional actual archive V3 scenarios pass. [V3 evaluation](v3-evaluation.json) and [existing regression](shopping-evaluation.json).
- Native Vite production build succeeds. No React or new services provisioned.
- V3 additive migration executed against the existing 45,650-product Neon staging branch, six new tables; empty evidence tables verified. No production record writes.
- Local Playwright could not launch: installed /usr/bin/chromium wrapper points to missing binary. Browser suite extended and GitHub CI artifact collection configured; do not claim screenshots or full visual E2E until CI results exist.
- Promptfoo updated for multilingual/filter/bundle/grounding checks; run in a populated local API environment with `npx promptfoo eval -c promptfooconfig.yaml --no-cache`. No real mic, signed-in cloud E2E, visual corpus, review source, chart or compatibility source verified.
- Production readiness: PR/staging candidate, not ready to claim complete. Review CI, confirm runtime least privilege, merge only when approved, migrate production owner schema, deploy API first and then frontend, verify health and catalog/multilingual/compare/bundle/unsupported states. Roll back app version if needed; additive tables are safe to retain. 
