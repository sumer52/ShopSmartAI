# ShopSmart AI — Frontend upgrade (2026-12-30)

> **Final delivery report (2026-12-31 gap audit) is at the end of this file**
> and supersedes earlier sections where they conflict — notably the theme:
> the shipped theme is **light ivory + muted antique gold, borderless, quiet
> sidebars** (PR #14–#20, preview live), not the dark black+gold described in
> the historical section below. Frontend tests: **63/63** after the gap audit
> (51 before it). No push/deploy/DB/production change in the gap-audit pass.

Scope: frontend only (`frontend/index.html`, `app.js`, `shopping-ui.js`,
`style.css`, new tests). No backend, `master.py`, DB, push or deploy changes.
The existing Vite + vanilla JS stack, typography (Nunito Sans + Georgia
display), ShopSmart monogram shape and all API contracts are preserved. The
colour theme was changed after PR #14 at the user's request — see
"Theme: dark premium black + gold" below; that change is local only so far
(no push, preview or deploy yet). A React rewrite was rejected: the app is a single-surface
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

### Theme: dark premium black + muted antique gold (2026-12-30, after PR #14)
The user disliked the warm-ink/botanical theme and chose dark premium
black + gold, then found the first champagne gold over-highlighted, so the
gold was toned down the same day: saturation cut from 53–66% (HSL) to
≤40% on every gold role, borders desaturated toward taupe, the primary
button softened to an antique fill, price dimmed, and
selected/compare/wishlist states moved to a near-surface tint
(`#282219`) with a soft `--line-strong` ring instead of a bright gold
outline. Black surfaces and warm off-white text are unchanged. Palette
(single token block at the top of `style.css`; the old duplicated V3.5
palette block was removed):

| Role | Hex |
|---|---|
| Canvas `--bg` / rail `--rail` | `#0B0A08` / `#12100C` |
| Surface `--surface` / raised / hover | `#181510` / `#23201A` / `#2B261D` |
| Borders `--line` / `--line-strong` (subtle taupe-gold) | `#332E26` / `#6B5F4A` |
| Text `--text` / muted `--muted` | `#F5EFE3` / `#CBC0AA` |
| Accent `--accent` (muted champagne) / antique `--gold` | `#C0A87E` / `#A98D5C` |
| Primary button / hover, label `--accent-dark` | `#B89B6A` / `#C6AB7C`, label `#1A1408` |
| Price `--price` / focus `--focus-color` | `#C2A878` / `#CDB691` |
| Semantic green / warn | `#A9C79B` / `#EEA26B` |
| Selected & compare-diff `--selected-bg`/`--different-bg`, user bubble, toast | `#282219`, `#241F18`, `#211D16` |

Muted antique gold only — no neon/harsh yellow, no decorative gradients
(ambient wash stays off; skeleton is solid + opacity pulse; the only
gradients left are the disabled ambient layer and grain, re-tinted to the
muted gold at lower alpha). Hover borders use `--line-strong`, not the
accent; focus-within keeps the muted accent border plus a faint ring, and
the keyboard focus outline (`--focus-color`) stays clearly visible. Every hardcoded
colour in `style.css` now goes through a token (remaining hexes are token
definitions, gold alpha tints and neutral black shadows): header/mode
strip, composer + hero form, prompt tiles/icons, product cards and hover,
badges (`rec-label`), budget slider, filter/lang chips, wishlist-save and
compare pressed states (muted champagne on `--selected-bg`, soft ring), comparison difference
highlight, dialog/backdrop, toast, skeleton, scrollbars, selection.
`index.html` `theme-color` is `#0B0A08` with `color-scheme: dark` meta;
`public/404.html` matches the canvas with a muted-accent link; the logo bag keeps brand deep gold `#C9A24B` (mark only) with an
off-white sparkle and favicons/apple-touch icon were regenerated
(`npm run brand`, background `#0B0A08`). `app.js` had no hardcoded colours;
the only hexes in `shopping-ui.js` are semantic product-colour swatches,
left as-is. There are no charts to retheme (the size chart is a form/table
using the same tokens). **Light mode does not exist** in this app
(`color-scheme: dark` only, no toggle, no `prefers-color-scheme`); dark
stays the default and only scheme, and because all colours are tokens a
future warm-ivory + black + gold light theme only redefines the first
`:root` block. Reduced-motion behaviour is unchanged.

Computed contrast (WCAG relative luminance; worst case across
bg/rail/surface/raised/hover/selected/bubble/different/toast/composer/
photo surfaces, asserted in `frontend/tests/theme.test.mjs`, which also
caps gold saturation and bans the old bright hexes in `style.css`): text
≥13.1:1, muted ≥8.3:1, muted accent ≥6.5:1, price ≥6.6:1, green ≥8.1:1,
warn ≥7.2:1, primary-button label 6.9:1 (hover 8.3:1), focus ring
≥7.7:1 on every surface (10.1:1 on canvas), strong border 3.2:1 on
canvas. All text pairs pass AA; focus/border pass non-text AA (3:1).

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
  | CSS | 46.44 kB (gzip 11.02) | 51.06 kB (gzip 11.87); black+gold theme: 53.81 kB (gzip 12.10) |
  | index.html | 9.42 kB (gzip 2.93) | 15.28 kB (gzip 4.54); theme meta: 15.32 kB (gzip 4.54) |

  Theme change bundle delta: CSS +2.75 kB (+0.23 kB gzip, longer token
  names/references), initial JS byte-identical at 88,753 B, lazy chunks
  unchanged. Build succeeds with the same pre-existing zod comment warning.

- Lighthouse: **unmeasured** — no Chromium/Lighthouse in this environment.

### Accessibility
Semantic landmarks, skip link, labelled controls, `role=log` + polite
announcer, native dialogs, visible focus, aria-pressed toggles, live regions
for status/toast/counts. Computed contrast for the black + gold theme is in the Theme section
above (all text ≥ WCAG AA, most ≥ AAA; machine-asserted in
`tests/theme.test.mjs`). axe-core is a devDependency but **axe was not run**:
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
- Frontend: **43/43 pass** (`npm test` in `frontend/`; 39 after PR #14, was
  18 before this upgrade). New: `ui-plan-scenarios.test.mjs` (10 named
  behaviours + 100 generated scenarios + helper units), `homepage.test.mjs`
  (sections wired, no fake proof, filters/cancellation, a11y basics, lazy
  motion) and `theme.test.mjs` (black + gold tokens defined once, AA
  contrast for text/accent/price/badges/buttons/focus, no legacy palette
  hexes in CSS/HTML/404/logo, components use tokens). `npm run check` clean.
  The theme change still needs a browser visual pass on the next preview —
  it has not been pushed, previewed or deployed.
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

## Preview deployment — PR #14 / `ca86156` (2026-12-30, ~23:26–23:29 IST)

Note: this preview carries the pre-theme-change (botanical) palette; the
black + gold theme above is a later local change awaiting its own
PR/preview.

Verdict: **PREVIEW LIVE AND VERIFIED (HTTP level); production untouched.**
PR #14 merged as `ca861563022fdcb2b5d0ac8be0fb11fd86cca1cd` on
`shopsmart-v4-advisor`. The worktree `frontend/` tree is byte-identical to
`ca86156:frontend/` for all 22 tracked files (verified by git blob hash).
No settings, env, domain or protection changes were made.

**Git deployment appeared** — Vercel git connect is working: deployments
now carry `source: git` plus GitHub meta (ref/sha/repo), including branch
previews. Recent provenance (`list_deployments`, project
`shopsmartai-app` / `prj_pR1Z03ze52aaLoDUR4Hf2OSlIHAC`):

| Deployment | Target | State | Created (IST) | Provenance |
|---|---|---|---|---|
| `dpl_H5wipck1uq8eqn3KgRuVb4udSezP` | preview (`null`) | READY | 23:27:40 | Manual `upload_file` ×17 + `create_deployment` of the `ca86156` frontend tree (this pass), https://shopsmartai-32q4nl9t4-sumer7.vercel.app |
| `dpl_EeRK8SvmDt623F1iGEXUcd2ycbLT` | preview | ERROR | 23:27:26 | First manual attempt: failed with `The specified Root Directory "frontend" does not exist` — git connect set the project root directory to `frontend/`, so manual uploads must now prefix file paths with `frontend/` (the retry above did; no settings changed) |
| `dpl_FEoS22p4s3xJddpUEboML9ARSwYf` | preview (`null`) | READY | 23:25:59 | **Git** (`source: git`), ref `shopsmart-v4-advisor`, sha `ca86156`, https://shopsmartai-6vawo6k3m-sumer7.vercel.app, branch alias `shopsmartai-app-git-shopsmart-v4-advisor-sumer7.vercel.app` (also verified 200) |
| `dpl_CV7urgbMTK2rjUXUT8jp5Hda8NhM` | preview | READY | 23:25:38 | Git, ref `feat/frontend-upgrade-v5`, sha `0c66837` |
| `dpl_3gHRPuPbwpMvEiZqL9vsQUbhJCA4` | preview | READY | 23:20:39 | Git, PR #13 merge `028e119` |
| `dpl_H8VbUKDLnWyEVcvqqJjvYXqiyGuz` | **production (unchanged)** | READY | 2026-12-28 | Pre-git manual deploy, `meta: {}`; still serves the old build (5,648-byte HTML, `/robots.txt` 404) at `shopsmartai-app.vercel.app` |

Both `ca86156` previews (manual + git) were verified via the authorized
Vercel connector fetch (previews remain SSO-protected: unauthenticated
request 302s to Vercel SSO, `X-Robots-Tag: noindex`):

| Check | Result (both previews) |
|---|---|
| `GET /` | 200, 15,440 bytes; title `ShopSmart AI — Shop with confidence`, meta description, canonical, robots meta, OG (type/site_name/title/description/url/image), Twitter card, JSON-LD all present |
| Homepage markers | `Start shopping`, `Shop by category`, `Start from a popular category`, `How it works`, hero heading present in static HTML |
| JS/CSS | Initial JS 200, 88,753 B (gzip ≈29,174 B), no backend hostname (relative API); lazy motion chunk 13,631 B and lazy auth chunk 159,630 B both 200; CSS 200 with immutable cache — git build 51,060 B vs manual build 49,822 B (git CSS additionally contains `.filter`/`.sticky` utilities; JS text is identical). Bundle sizes match the Performance table above |
| `/robots.txt`, `/sitemap.xml` | 200 with expected content |
| Unknown path | 404 with custom `404.html` (`Page not found — ShopSmart AI`) |
| Security headers on `/` | CSP `default-src 'self'; script-src 'self'; … frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), geolocation=(), payment=()`, HSTS, `Cache-Control: public, max-age=0, must-revalidate` |
| `GET /health` via preview rewrite | 200 from staging backend: `status ok`, Neon PostgreSQL, `catalog_count 45650`, `assistant_version 0.7.6` |
| `GET /api/categories` via preview rewrite | 200, 27 categories, counts sum 45,650 |

Limitations of this pass: HTTP-level only — no browser was available, so
Lighthouse, axe-core, screenshots/visual QA at 320–1920 px, and
guest/signed-in chat interaction in a real browser remain unrun (see
Limitations below). The git preview is the canonical `ca86156` preview
going forward; the manual preview is a duplicate created to verify the
upload path still works under the new root-directory setting.

## Limitations / follow-ups
1. Browser visual QA + axe + Lighthouse pending a preview environment.
2. Token streaming would need a backend change; status streaming is honest today.
3. Long message lists are not virtualized (history capped at 30 chats × 40
   messages in storage; `content-visibility` was removed earlier for card
   layout correctness).
4. Recently-viewed/saved cards on the homepage reuse chat card actions;
   "Select to buy" starts a conversation, by design.


---

## Final delivery report — gap audit (2026-12-31)

Method: audited the 17-section upgrade spec against the current worktree
(PR #14–#20 state: homepage, chat history/stop/regenerate/edit/copy/retry/
voice/language, `ui_plan` + 100 scenarios, 27 categories, compare 2–4, light
ivory theme, borderless, quiet sidebars, 51 frontend tests, preview live),
then implemented every feasible remaining gap in vanilla JS. No React
rewrite, no new dependency, no backend/DB/push/deploy change.

### Implemented in this pass

- **File upload (honest/API):** drag-drop dropzone + paste (dialog and
  composer) + picker, image preview with name/size, remove/replace,
  shared `validateUpload` (PNG/JPEG/WebP, ≤2 MB, empty/oversize/wrong-type
  messages). Copy states plainly that image search
  (`POST /api/v3/image-search`, not stored) is the only upload — documents/
  PDFs are not supported because no such API exists. Preview object URLs
  are revoked on remove/close.
- **Streaming status:** real NDJSON status events now render as a deduped,
  capped step list in the loading panel with honest elapsed/meta copy
  ("status updates come from the server; the answer arrives when ready").
  Still no token streaming and no fake typing — backend emits status+final.
- **Virtualization (lite):** message list renders only the latest 24
  messages (`messageWindow`); "Show earlier messages (N hidden)" expands by
  24. Storage caps unchanged (30 chats × 40 messages). Not true DOM
  virtualization — see Partial below.
- **Carousel pattern:** keyboard ←/→/Home/End, `role=region` +
  `aria-roledescription=carousel`, labelled prev/next, focus-visible ring,
  reduced-motion-aware scrolling (already), scroll-snap + counter (already).
- **Table compare:** "Differences only" toggle (hides identical rows, counts
  them, "Not recorded" never counts as a difference) and "Copy comparison"
  (markdown, pipe-escaped, respects diff-only) on top of existing 2–4 cap,
  sticky spec column/header, highlight toggle, add/remove, verdict.
- **Toast/drawer polish:** bounded deduped toast queue (cap 3), dismiss
  button, pause on hover/focus, 3.6 s dwell; drawer Escape/scrim returns
  focus to the opener (inert siblings + scrim already present).
- **Markdown:** pipe tables and blockquotes added to the safe parser/renderer
  (inert tokens, `textContent` DOM, malformed tables fall back to
  paragraphs, raw HTML/`javascript:` links stay literal).
- **Suggested follow-ups:** data-backed only (`suggestedFollowups`): compare
  top two (≥2 products), cheaper options, show five more (only when
  `matching_count` exceeds shown), "Why these?" — suppressed when backend
  choices/clarification exist, on errors, or with no products. Wired into
  both `ui_plan` and legacy render paths, latest message only.
- **Filters sync:** catalog browse filters (query/category/brand/budget/
  min-rating/sort) sync to the URL via `replaceState` (validated
  `parseCatalogParams`/`catalogParamsQuery`, defaults omitted) and deep
  links prefill + auto-search; clear-filters clears the URL too. Chat
  refinements already synced to backend criteria.
- **Animations/reduced-motion:** global `prefers-reduced-motion` kill-switch
  verified + new components (dropzone/toast) covered; manual motion profile,
  data-saver and hidden-tab handling already present.
- **Mobile widths CSS tests:** static tests assert breakpoints
  320/360/390/580/600/720/768/1150, `overflow-x:clip`, `minmax(0,…)` guards,
  44 px targets, dropzone/toast small-width rules. This is CSS-contract
  testing, not visual verification (no browser here).

### Per-section status (17 sections)

| # | Section | Status | Evidence / remaining gap |
|---|---|---|---|
| 1 | Homepage / welcome | Implemented | Hero, live counts, categories, starters, how-it-works, demo table labelled placeholder, personalization, language, recent, footer (PR #14–20) |
| 2 | Chat thread & history | Implemented | Search/rename/delete, guest local + cloud, stop/regenerate/edit/copy/retry, autoscroll + jump-to-latest |
| 3 | Composer & input | Implemented | Labelled, Enter/Shift+Enter, char count, voice (Web Speech + record/file fallback), language switch, paste/drop image now |
| 4 | File upload | Implemented (image only) | Dropzone/paste/picker/preview/validation → `/api/v3/image-search`; generic document upload **blocked**: no backend API, UI says so |
| 5 | Streaming & status | Partial | Real status steps + elapsed; token-by-token streaming **blocked** on backend (NDJSON status+final only) |
| 6 | Logical UI (`ui_plan`) | Implemented | Validator sole layout authority, 100 scenarios + named behaviours tested |
| 7 | Categories & product cards | Implemented | 27 categories, facets/refinements, honest price provenance, "Not recorded" specs, wishlist/compare/details/source |
| 8 | Comparison table | Implemented | 2–4, sticky column/header, highlight, differences-only, copy markdown, add/remove, verdict only from backend |
| 9 | Filters & search sync | Implemented | Brand/rating/sort/budget/category, debounce + abort, URL sync + deep links, chat refinements → criteria |
| 10 | Markdown & content | Implemented | Headings/lists/quote/table/code/links, inert rendering, sources list |
| 11 | Follow-ups & clarification | Implemented | Backend choices/clarifications + data-backed suggested follow-ups, latest-only |
| 12 | Toast / drawer / dialog | Implemented | Toast queue/dismiss/pause; drawers inert+scrim+Escape+focus-return; native `<dialog>` |
| 13 | Carousel & media | Implemented | Scroll-snap carousel, keyboard, counter, lazy images, credits, zoom dialog; no autoplay (deliberate) |
| 14 | Theme & design system | Implemented | Light ivory + muted antique gold, borderless, quiet sidebars, tokens, AA contrast machine-asserted (`theme.test.mjs`) |
| 15 | Motion & responsive | Partial | Transform/opacity 120–240 ms, reduced-motion + profiles; CSS-contract tests at 320–1150 px, but **visual QA at 320–1920 px blocked** (no browser) |
| 16 | Performance & virtualization | Partial | Lazy motion/auth chunks, debounce/abort/cache, message windowing (24); true virtualization not done — capped history makes it low-value, revisit if caps rise. Bundle after this pass: initial JS 99.64 kB (gzip 32.93), CSS 64.47 kB (gzip 13.89), lazy motion 13.63 kB, lazy auth 159.63 kB |
| 17 | Accessibility & verification | Partial | Landmarks/skip link/labels/live regions/focus/aria-pressed, static a11y tests; **axe, Lighthouse, Playwright, screenshots blocked** — no Chromium/Playwright/Lighthouse in this environment (axe-core is installed but needs a browser; Playwright spec exists at `tests/e2e/test_conversation_ui_playwright.py`, not run) |

### References evaluated (patterns only — no code copied, nothing installed)

Licenses as published by each project; re-verify before ever vendoring code.

| Reference | Verdict | License |
|---|---|---|
| shadcn/ui | Adopted pattern: tokens, dialog/table composition | MIT |
| Radix Primitives | Adopted pattern: dialog/drawer focus + aria via native `<dialog>`/inert | MIT |
| Tailwind CSS | Already in stack (v4 Vite plugin) | MIT |
| Lucide | Already in stack, tree-shaken | ISC |
| Sonner | Adopted pattern: toast queue/dismiss/pause (this pass) | MIT |
| Vaul | Adopted pattern: mobile drawer + scrim + focus return | MIT |
| Motion (`motion/mini`) | Already in stack, lazy-loaded | MIT |
| assistant-ui | Adopted pattern: composer, message actions, thread history, attachments (paste/drop) | MIT |
| Vercel AI Elements | Adopted pattern: chat component composition | Apache-2.0 (legacy; now part of shadcn/ui, MIT) |
| Vercel AI SDK | Evaluated, not adopted: would need React + backend streaming change | Apache-2.0 |
| react-dropzone | Evaluated, pattern reimplemented natively (dropzone/paste/validation) | MIT |
| Embla Carousel | Evaluated, not adopted: scroll-snap + keyboard suffices, no autoplay wanted | MIT |
| TanStack Virtual | Evaluated, not adopted: React-first; windowing covers capped history | MIT |
| react-markdown / remark | Evaluated, not adopted: existing inert-token parser is safer/smaller | MIT |
| cmdk | Evaluated, not adopted: no command palette in spec; history search exists | MIT |
| GSAP | Evaluated, rejected: non-OSS license terms + heavier than Motion | GreenSock standard (no-charge, not MIT) |
| Commerce comparison tables (general) | Adopted pattern: sticky spec column, difference highlighting/diff-only | — (generic pattern) |

### Tests (this pass)

- Frontend: **63/63 pass** (`npm test`; was 51). New
  `frontend/tests/gap-audit.test.mjs` (12 tests): upload validation,
  windowing, status steps, follow-ups, filter URL round-trip/validation,
  comparison markdown/diff-only, toast queue, markdown table/quote safety,
  carousel keyboard, drawer focus return, mobile-width/reduced-motion CSS
  contract, static a11y basics. `npm run check` clean; `npm run build`
  succeeds (sizes in §16).
- Backend: **not run** — no pytest/FastAPI in this environment and this pass
  touches no backend code. `python3 -m compileall backend tests` passes;
  `backend.ui_plan` imports cleanly; `backend.category_schemas` exposes 27
  categories.
- Browser: **unavailable** — no Chromium/Chrome/Playwright/Lighthouse
  binary; axe-core present in `node_modules` but cannot run without a DOM
  browser. No screenshots captured. Visual QA + axe + Lighthouse +
  Playwright remain for the next preview pass.

### Remaining honest gaps

1. Token streaming needs a backend change; status streaming is honest today.
2. Generic file/document upload needs a backend API; UI explicitly refuses.
3. True list virtualization not implemented (windowing instead).
4. Browser visual QA (320–1920 px), axe, Lighthouse, Playwright, screenshots
   pending a browser/preview environment.
5. This pass is local only: no push, preview, deploy, DB or production change.

## Premium site audit pass (2026-12-31)

Applied [premium-site-audit-skill](https://github.com/ashukumar-tech/premium-site-audit-skill)
(MIT) across homepage/chat/cards/compare/sidebar/composer/dialogs/mobile.
Full report: `docs/PREMIUM_SITE_AUDIT_2026-12-31.md`. Score **15/24 → 23/24**
(remaining point: sliding tab marker — no tab component exists to attach it
to). Fixes: undo toasts for clear shortlist/recent/preferences and
remove-from-compare (server deletes still confirm), dialog outside-click
close, settings-menu/dialog origin animation, catalog skeleton cards +
`aria-busy` on send/compare/catalog/auth/bundle/home, guarded View
Transitions for new-chat/history switching, list-enter for new shortlist
rows, eased compare count + wider `tabular-nums`, empty states with a next
action, one type scale, premium easing `cubic-bezier(.22,1,.36,1)` with
120/200/280ms timing. Light ivory theme, borderless quiet layout and the
logical `ui_plan` renderer are unchanged; historical prices are deliberately
not count-animated. The skill's `audit.py` was inspected but not executed
(cloned content failed this environment's execution-risk check); its nine
regex hints were replicated with grep — 9/9 found before and after.
Frontend tests **75/75** (63 + 12 new `tests/premium-audit.test.mjs`);
`npm run check` and `npm run build` pass. Browser visual QA still pending.
Local only: no backend/push/deploy/DB/production change.
