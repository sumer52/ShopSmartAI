# ShopSmart AI — design system

**Design direction:** an editorial shopping desk in dark premium black +
muted antique gold (theme chosen 2026-12-30, replacing the
warm-ink/botanical palette; gold toned down later the same day after the
user found the first champagne gold over-highlighted). Deep warm-black
surfaces, one desaturated champagne accent, warm off-white text, and —
per the user's later "border remove" + "lighting" notes the same day —
no visible borders: cards, chips, inputs, sidebar, compare table,
dialogs and buttons separate by surface contrast, spacing and soft
shadow, lit by a faint warm ambient glow (top/hero), gentle card hover
light and a quiet composer glow. Solid colours only apart from that
low-alpha lighting wash; no neon or decorative gradients. Gold is
an accent, not a highlight: it never outlines selected/compare/wishlist
states (tinted fill + accent text + weight + check label instead) and
the primary button is a soft antique fill. It
uses actual catalog photography rather than generated product images. Dark
is the only scheme (`color-scheme: dark`); there is no light mode — every
colour flows through the tokens below, so a future warm-ivory light theme
only redefines the first `:root` block in `style.css`.

## Visual tokens

| Role | Token |
|---|---|
| Canvas (deep warm black) | `--bg #0B0A08` |
| Navigation rail | `--rail #12100C` |
| Product / dialog surface | `--surface #181510` |
| Elevated interaction / hover | `--raised #23201A` / `--raised-hover #2B261D` |
| Borders (removed; near-surface tints only) | `--line #211D16`, `--line-strong #2E2920`; components set `border-color:transparent` and rely on elevation |
| Main text (warm off-white) | `--text #F5EFE3` |
| Secondary text | `--muted #CBC0AA` |
| Accent / links / focus (muted champagne) | `--accent #C0A87E`, focus `--focus-color #CDB691` |
| Primary action (soft antique fill) | `--primary #B89B6A` (hover `#C6AB7C`) with `--accent-dark #1A1408` label |
| Historical price | `--price #C2A878`; antique gold `--gold #A98D5C` (step rules, active markers) |
| Semantic | `--green #A9C79B` (matched), `--warn #EEA26B` (unknown/warning) |
| States | `--selected-bg`/`--different-bg #282219` (near-surface tint, no ring), `--bubble-bg #241F18`, `--toast-bg #211D16` |

Contrast (WCAG, computed; asserted in `tests/theme.test.mjs`, which also
caps gold HSL saturation ≤40% — the over-highlighted golds were 53–66% —
so bright gold cannot creep back): text 13.1–17.3:1, muted 8.3–11.0:1,
muted accent 6.5–8.6:1, price 6.6–8.6:1, green 8.1:1+, warn 7.2:1+ across
all surfaces; primary-button label 6.9:1 (hover 8.3:1); focus ring
7.7–10.1:1 on every surface (non-text AA is 3:1) — the 2px focus ring
and the composer/hero focus ring stay fully visible without borders,
inputs read as raised/inset wells, and compare/spec rows separate by
zebra tint (different-cell tint wins). Border tokens are asserted
near-surface (<1.5–1.9:1 vs surfaces) so outlines cannot creep back.
All text pairs ≥ AA.

- Keep the ShopSmart monogram shape; the bag keeps the brand deep gold `#C9A24B` (mark only; UI gold tokens are the muted palette above) with an off-white sparkle, favicons regenerated via `npm run brand` on `#0B0A08`. Nunito Sans Variable is the UI face, with native Georgia as the editorial welcome heading. No extra fonts or remote font dependency.
- Use 7–13px radii, no visible borders (surface contrast + soft shadow + spacing), 44px primary/touch controls, and restrained opaque panels. Lighting is CSS-only and faint: warm ambient/hero glow, hover light on cards/tiles/prompts, composer glow at rest and on focus; it stops under reduced-motion, balanced/reduced motion profiles and the quiet-motion toggle. Prices, quantities and budget controls use tabular numbers.
- Desktop: collapsible left rail, fluid central conversation and collapsible right shopping brief. Tablet: right drawer. Small mobile: both drawers, native conversation scrolling, sticky composer. All account, catalog, detail, saved, recent, data-source, image, voice, size and review surfaces use the same native dialog.
- Welcome features three curated search queries for products with approved image evidence. Render only real API-returned records, historical prices and source attribution. If the active catalog has no eligible photos, omit the section entirely.
- Use source photos in a native CSS scroll-snap gallery with explicit previous/next buttons, live image count, image expansion, zoom and back-to-details. Keep full source titles and photo credits.
- Retain keyboard focus after message-card save/compare rerender; describe save/compare action using an actual live toast. Use native dialogs, semantic headings, aria-pressed, visible focus, labelled forms and inert sibling regions during mobile drawers.

## Motion

- Motion mini handles latest-message and initial welcome entrance, between 120 and 240ms; CSS handles button feedback, stateful hover, drawers, dialogs, filter chips, focus, loading and toast.
- An inert fixed ambient layer uses original CSS grain and slow lighting (no external image, GPU engine, canvas or WebGL). Pause via persisted navigation control, hidden tab, reduced-motion preference, data saving or constrained devices.
- Do not hijack scrolling. Native scrolling and scroll-snap are used for chat, forms and product galleries. CSS transforms and opacity are preferred; no global requestAnimationFrame animation loop.
- Keep the documented backend/API contract. No new routes, product records, login mechanism or deployed environment configuration were introduced.

## References and decisions

| Repository | Use | License reviewed |
|---|---|---|
| [React Bits](https://github.com/DavidHDev/react-bits) | Reference for restrained ambient effects only; all CSS authored here, no React component port or package. | MIT + Commons Clause (see repository license) |
| [Motion](https://github.com/motiondivision/motion) | Existing direct `motion/mini`, enhanced entrance animation. | MIT |
| [Lenis](https://github.com/darkroomengineering/lenis) | Reviewed; excluded to preserve normal chat and accessibility scrolling. | MIT |
| [Embla Carousel](https://github.com/davidjerleke/embla-carousel) | Reviewed; native scroll snap is sufficient for this DOM-based gallery, no package. | MIT |
| [Lucide](https://github.com/lucide-icons/lucide) | Existing direct tree-shaken icon integration retained. | ISC |
| [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) | Accessibility, input, typography, responsive, motion, and performance audit guidance. | MIT |

Applied Frontend Design, UI/UX Pro Max, Design Taste Frontend, Impeccable and Web Design Guidelines: original visual direction, restrained operating surface, semantic controls, clear language, testing at six requested widths and accessible focus. React-only components are not installed in the vanilla Vite project. The only added dependency is dev-only axe-core (MPL-2.0) for browser audits.
