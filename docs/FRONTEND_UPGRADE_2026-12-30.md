# ShopSmart AI — Frontend upgrade (2026-12-30)

Scope: frontend only (`frontend/index.html`, `app.js`, `shopping-ui.js`,
`style.css`, new tests). No backend, `master.py`, DB, push or deploy changes.
The existing Vite + vanilla JS stack, branding (warm ink / paper / botanical /
gold, Nunito Sans + Georgia display, ShopSmart monogram) and all API contracts
are preserved. A React rewrite was rejected: the app is a single-surface
conversational UI with a validated `ui_plan` renderer; React + Radix/shadcn
would add a large runtime for patterns that native `<dialog>`, CSS drawers and
the existing renderer already cover.

## What shipped

### Homepage (welcome surface, shown when the conversation is empty)
- Hero with eyebrow, headline, honest lede, prominent conversational input +
  **Start shopping** (sends through the same chat pipeline), live catalog note
  (`N documented products across M categories`, from `/health` + `/api/categories`),
  curated starter prompts, browse-catalog and sign-in actions.
- **Shop by category**: every category from the API with its real product
  count; skeleton tiles while loading; explicit retry button on failure.
  Clicking opens catalog browse pre-filtered to that category.
- **Popular starters**: generated only from the largest non-empty categories
  the API reports (`popularQueries`); empty categories never produce a query.
- **How it works** (3 steps), **comparison demo** explicitly labelled
  "Example layout only — placeholders, not real products or prices",
  **personalization** explanation (consent-gated memory, guest-local vs
  signed-in cloud, delete path), **language switcher** (English / हिन्दी /
  తెలుగు / Hinglish / Auto, synced with the header selector and persisted),
  **recently viewed** (real local history, clearable, hidden when empty),
  and a footer with data-source, privacy, support and sign-in dialogs.
- No testimonials, user counts, discounts or retailer claims anywhere.

### Chat UI (mostly pre-existing, verified + completed)
New chat, history with search/rename/delete (localStorage for guests, cloud
workspace + server session delete when signed in), stop (AbortController),
regenerate/retry, edit-and-resend, copy, safe markdown (DOM built with
`textContent` only; raw HTML and `javascript:` links stay inert), image search
(backend `/api/v3/image-search`, 2 MB, not stored), voice (Web Speech API
where supported, recording/file transcription fallback via `/api/v3/voice`),
language switching, `ui_plan` follow-ups/clarifications, accessible composer
(label, Enter/Shift+Enter, character count near the 2000 limit), autoscroll
only when near bottom + "Jump to latest", responsive sidebar/context drawers
with scrim, inert siblings and Escape-to-close, loading skeleton + status
stream, error state with retry, 401 sign-in CTA.
Streaming honesty: the backend streams NDJSON **status + final** events, not
token-by-token text; the UI shows the real status messages and does not fake
typing.

### Logical UI (`ui_plan` only)
The client validator remains the sole layout authority: greeting/help turns
never render commerce components, interactive components only on the latest
message, every component must be backed by message data, unknown/duplicate
types are dropped, answer text is never lost. Named table behaviours
(greeting, AMOLED, categories, laptop clarification, flexible budget slider,
Samsung filter, compare, cheaper follow-up, category switch, no-match) plus
100 generated scenario combinations are covered in
`frontend/tests/ui-plan-scenarios.test.mjs`.

### Categories, cards, comparison, filters
- All 27 `category_schemas` categories flow through API facets/refinements
  (category-specific attributes, units and counts); absent specs render as
  "Not recorded", never as verified values.
- Product cards: image (lazy, carousel, credits), title, brand/model, price
  with honest provenance label (`Recorded dataset price` vs live only when the
  API explicitly flags it), snapshot date, rating/review count or "not
  recorded", specs, match reason, documented pros/limitations when present,
  wishlist (Save), compare, details, source link.
- Comparison: 2–4 products (cap enforced with feedback), sticky specification
  column + sticky header, contained horizontal scroll on mobile, difference
  highlighting that ignores "Not recorded", best-match reasons and verdict
  rendered only when the backend provides them, no fabricated scores.
- Catalog browse filters now include brand, minimum rating and sort (existing
  API params `brand`, `min_rating`, `sort`) alongside name/category/budget,
  with clear-filters, 350 ms debounced auto-search on filter change, and
  AbortController cancellation of superseded requests. Chat refinements
  (brands include/exclude, product type, attributes, sort) already sync to
  backend criteria.

### Design system, motion, responsive
Existing tokens extended with spacing/measure tokens; one radius/duration
scale; decorative gradients removed (ambient wash and skeleton are solid +
opacity pulse). Motion stays transform/opacity, 120–240 ms, with
`prefers-reduced-motion`, manual motion profile, data-saver/constrained-device
and hidden-tab handling. Layouts use `minmax(0,1fr)`, `overflow-x:clip`,
contained table scroll and 44 px touch targets for 320–1920 px widths
(code-reviewed; see Limitations for visual verification status).

### Performance
- `motion/mini` is now lazy-loaded (dynamic import): initial JS shrank despite
  new features; auth (`@neon/auth`) was already a lazy chunk.
- Images lazy + async decoding; fonts self-hosted variable with unicode-range
  subsets; request cancellation + debounce + category caching as above.
- Bundle (Vite build, this worktree):

  | Asset | Before | After |
  |---|---|---|
  | Initial JS | 90.96 kB (gzip 30.50) | 88.75 kB (gzip 29.27) |
  | Lazy motion chunk | — (in initial) | 13.63 kB (gzip 5.46) |
  | Lazy auth chunk | 159.63 kB | 159.63 kB (unchanged) |
  | CSS | 46.44 kB (gzip 11.02) | 51.06 kB (gzip 11.87) |
  | index.html | 9.42 kB (gzip 2.93) | 15.28 kB (gzip 4.54) |

- Lighthouse: **unmeasured** — no Chromium/Lighthouse in this environment.

### Accessibility
Semantic landmarks, skip link, labelled controls, `role=log` + polite
announcer, native dialogs, visible focus, aria-pressed toggles, live regions
for status/toast/counts. Computed contrast on the dark surface: body text
15.7:1, muted 8.6–10.1:1, accent 9.1:1, price gold 8.7:1, primary button
10.3:1 (all ≥ WCAG AA). axe-core is a devDependency but **axe was not run**:
it needs a real browser, which is unavailable here; manual/static checks are
in `frontend/tests/homepage.test.mjs`.

## References studied (patterns only — no code copied, nothing installed)

| Reference | Pattern adapted | License |
|---|---|---|
| shadcn/ui | Token-driven components, dialog/table composition | MIT |
| Radix Primitives | Dialog/drawer focus + aria behaviour (native `<dialog>` + inert) | MIT |
| Tailwind CSS | Utility/token discipline (already in stack) | MIT |
| Lucide | Icons (already in stack, tree-shaken) | ISC |
| Sonner | Toast placement/timing | MIT |
| Vaul | Mobile drawer behaviour (CSS drawer + scrim) | MIT |
| Motion | Entrance micro-animation (already in stack, now lazy) | MIT |
| assistant-ui | Composer, message actions, thread history patterns | MIT |
| Vercel AI Elements | Chat component composition ideas | Apache-2.0 (legacy project; now part of shadcn/ui, MIT) |
| Commerce comparison tables (general) | Sticky spec column, difference highlighting | — (generic pattern) |

## Tests
- Frontend: **39/39 pass** (`npm test` in `frontend/`; was 18). New:
  `ui-plan-scenarios.test.mjs` (10 named behaviours + 100 generated scenarios
  + helper units) and `homepage.test.mjs` (sections wired, no fake proof,
  filters/cancellation, a11y basics, lazy motion). `npm run check` clean.
- Build: `npm run build` succeeds; `vite preview` smoke test returned HTTP 200
  with the new homepage markup.
- Button audit: all 33 static buttons in `index.html` have handlers
  (`startShopping` submits the hero form); dynamically created controls are
  wired at creation. No dead buttons found; none removed except the
  compare-cap change (5 → 4, per spec) and gradient decoration.
- Backend: **not run** — no pytest/FastAPI in this environment and this change
  touches no backend code. Pure-Python sanity: `category_schemas` imports with
  27 categories; `ui_plan` imports cleanly.
- Playwright E2E spec exists at `tests/e2e/test_conversation_ui_playwright.py`
  but Playwright/Chromium are not installed here, so it was **not run** and no
  screenshots were captured. Visual verification at 320–1920 px still needs a
  browser pass (Vercel preview) before promotion.

## Limitations / follow-ups
1. Browser visual QA + axe + Lighthouse pending a preview environment.
2. Token streaming would need a backend change; status streaming is honest today.
3. Long message lists are not virtualized (history capped at 30 chats × 40
   messages in storage; `content-visibility` was removed earlier for card
   layout correctness).
4. Recently-viewed/saved cards on the homepage reuse chat card actions;
   "Select to buy" starts a conversation, by design.
