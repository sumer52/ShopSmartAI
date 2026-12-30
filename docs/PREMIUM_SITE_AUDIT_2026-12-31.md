# ShopSmart AI — Premium site audit (2026-12-31)

Applied [ashukumar-tech/premium-site-audit-skill](https://github.com/ashukumar-tech/premium-site-audit-skill)
to the whole ShopSmart AI frontend (`frontend/`: homepage, chat, product
cards, compare, sidebar/rail, composer, dialogs, mobile drawers).

## Source, license, method

- Repo inspected: `README.md`, `skills/premium-site-audit/SKILL.md`,
  `references/patterns.md`, `scripts/audit.py`. **License: MIT**
  (© 2026 Ashu Kumar / ARNZO) — patterns adapted, no code copied verbatim
  beyond the rubric's easing curve `cubic-bezier(.22,1,.36,1)`.
- The skill is a 12-point UI polish audit scored 0/1/2 per area (/24),
  a zero-dependency Python hint scanner, and micro-interaction patterns.
  Rules honoured: brand/colours/layout unchanged (light ivory, borderless,
  quiet layout, logical `ui_plan` renderer untouched), motion only answers
  an action, `transform`/`opacity` only, `prefers-reduced-motion` respected,
  no fake data.
- **Scanner caveat:** `audit.py` was read and inspected (pure stdlib
  `pathlib`/`re`/`sys`, nine regex hint checks, read-only) but **not
  executed**: the cloned content failed this environment's execution-risk
  check, which prohibits running it. Its nine checks were replicated with
  equivalent `grep` searches over `index.html`, `style.css`, `app.js`,
  `shopping-ui.js` instead. Result before and after: **9/9 hints found**
  (`:active`, `:focus-visible`, `prefers-reduced-motion`, skeleton/aria-busy,
  `role=status/alert`+`aria-live`, undo/confirm, transitions/keyframes,
  `tabular-nums`, empty states). Hints only — scoring below is from reading
  the actual code paths, per the skill's own warning.
- No backend, push, deploy, DB or production change. Local files only.

## Score: 15/24 → 23/24

| # | Area | Before | After | Verdict | Evidence |
| :-: | :--- | :-: | :-: | :--- | :--- |
| 1 | Press feedback | 2 | 2 | Pass, strengthened | Hover/`:active`/`:focus-visible` existed, but generic buttons snapped (transform wasn't transitioned) and links had no press state. Now `--duration-press:120ms` transitions transform on buttons/links/summary, `:active` scale .97/.98, fine-pointer hover lift on icon/nav/history. |
| 2 | Loading states | 1 | 2 | **Fixed** | Category skeleton tiles + chat skeleton lines existed; catalog search blanked the grid and nothing exposed `aria-busy`. Now catalog search shows 4 skeleton cards matching `.product` (110px photo block, 230px min-height), `aria-busy` on messages/content/catalog grid/home categories, skeleton pulse stops under reduced motion. |
| 3 | Async actions | 2 | 2 | Pass, strengthened | Chat already had status steps + Stop + in-place error; auth/catalog/bundle disabled + status text. Added `aria-busy` on send/compare/catalog/auth/bundle, compare label becomes "Comparing…", catalog submit "Searching…", send icon pulses while busy. |
| 4 | Destructive actions | 1 | 2 | **Fixed** | Delete chat + delete cloud data confirm (kept — server-side, irreversible). But clear shortlist / clear recently-viewed (dialog + homepage) / clear preferences / remove-from-compare were instant and unrecoverable. All now show a 7s undo toast (`restoreList` merges anything added meanwhile, dedupes by id). |
| 5 | Menus & dialogs | 1 | 2 | **Fixed** | Native `<dialog>` gave Esc + focus trap; settings/drawers had Esc + outside click/scrim. Dialog had **no outside-click close** and settings menu appeared without motion. Now backdrop click closes (pure `isBackdropClick` geometry, inside clicks never close), dialog animates 280ms from centre, settings menu 200ms from bottom-left (its trigger side). |
| 6 | Tabs & navigation | 1 | 1 | Partial (deliberate) | No tablist exists in this UI (mode is a `<select>`, language is `aria-pressed` chips), so a sliding tab marker would be decoration. Active history item now carries `aria-current="true"` + selected tint with eased transition; rail collapse and drawer motion already existed. Scored 1 honestly rather than inventing tabs. |
| 7 | Page changes | 1 | 2 | **Fixed** | Latest-message entrance existed; welcome↔chat and chat switching blinked. Now `transitionView()` uses View Transitions (240ms in / 140ms out) for new chat + history switch, guarded by support/reduced-motion/visibility, update always runs exactly once; welcome also fades in as fallback. |
| 8 | Lists | 1 | 2 | **Fixed** | Toast feedback + focus retention existed; add/remove were invisible swaps. New compare-shortlist rows enter with 280ms `list-in` (only genuinely new ids, tracked across renders — rerenders don't replay), removal is instant + undo toast. |
| 9 | Numbers | 1 | 2 | **Fixed** | `tabular-nums` on price/count/char-count; no number ever moved. Compare count now eases to its exact value in 300ms (`easedCount`, clamped, exact endpoints, instant under reduced motion); tabular digits extended to comparison/spec tables, rating line, catalog info, hero note, dataset rows. Historical prices are **not** count-animated — they must read as recorded facts, not live tickers. |
| 10 | Empty & error states | 1 | 2 | **Fixed** | History/catalog/categories already explained + offered retry/clear. Saved-products and recently-viewed empties were text-only; shortlist empty had no action. All three now explain and offer one clear next action ("Browse the catalog"). |
| 11 | Type & spacing | 1 | 2 | **Fixed** | Spacing tokens existed (`--space-1…6`); font sizes were ad-hoc per component. Added one type scale (`--text-xs…--text-display`, values identical to sizes already in use) and applied it to message, subtle, section/dialog/product headings and hero display. No visual size changed. |
| 12 | Access & speed | 2 | 2 | Pass, strengthened | Contrast asserted in `theme.test.mjs`, 2px focus ring, reduced-motion + motion profiles, product images lazy/async with reserved 320×220 space in fixed-height photo wells. Composer focus glow strengthened (still borderless, forced-colors outline retained); all new animation disabled under `prefers-reduced-motion` and the reduced profile. |

**Total: 15/24 → 23/24.** The one remaining point is #6's sliding tab
marker, which has no honest place in a UI without tabs.

Timing now follows the skill's scale: press/hover 120ms, menu/toggle
200ms, dialog/list/page 240–280ms, exits faster than enters, enter easing
`cubic-bezier(.22,1,.36,1)` adopted as the global `--ease`.

## Files changed

- `frontend/style.css` — final "Premium site audit" layer: ease/timing/type
  tokens, press feedback, skeleton cards, toast-undo, dialog/menu origin
  animation, view-transition CSS, list-enter, tabular numbers, mobile toast/
  dialog widths, reduced-motion kill switches. Ivory tokens untouched;
  layer adds no borders.
- `frontend/app.js` — undo-capable toast queue (`feedback(text,{label,fn})`),
  `transitionView`, `animateCount`, dialog backdrop close, `aria-busy`
  wiring, catalog skeleton, empty-state actions, `aria-current`,
  compare-busy label, new-row list-enter tracking.
- `frontend/shopping-ui.js` — pure helpers `easedCount`, `restoreList`,
  `shouldViewTransition`, `isBackdropClick` (unit-tested). `ui_plan`
  validation/rendering unchanged.
- `frontend/index.html` — `aria-busy` on home categories/messages,
  labelled compare count.
- `frontend/tests/premium-audit.test.mjs` — 12 new tests (one per rubric
  area: pure helpers + static CSS/JS/HTML contracts).
- `docs/PREMIUM_SITE_AUDIT_2026-12-31.md` (this file),
  `docs/FRONTEND_UPGRADE_2026-12-30.md` (appended section),
  `frontend/DESIGN.md` (motion note).

## Tests

- Frontend: **75/75 pass** (`npm test`; 63 baseline + 12 new premium-audit).
- `npm run check` clean; `npm run build` succeeds
  (CSS 68.56 kB / gzip 14.67 kB, main JS 102.92 kB / gzip 33.91 kB).
- Backend: untouched, not run.

## Remaining / not done

1. **Browser verification pending** — no live browser in this pass: visual
   check at 375px, keyboard-only walk, reduced-motion, dialog outside-click
   and view-transition behaviour need a preview/browser pass. Scores are
   code-evidence based, as the skill's scanner itself warns.
2. Tab sliding marker (#6) intentionally not implemented — no tab component.
3. `audit.py` itself not executed (execution-risk block on cloned content);
   equivalent grep replication reported above. Re-running the original
   script in a trusted environment should print `9/9 hints found`.
4. Exit animations for dialog/toast removal remain instant (native dialog
   close); enter motion + undo covers the feedback loop.
5. Local only: no push, preview, deploy, DB or production change.
