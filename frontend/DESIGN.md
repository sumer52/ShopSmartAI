# ShopSmart AI — design system

**Design direction:** an editorial shopping desk in dark premium black +
gold (theme chosen 2026-12-30, replacing the warm-ink/botanical palette).
Deep warm-black surfaces, one warm champagne-gold accent, warm off-white
text, muted gold borders; solid colours only, no decorative gradients. It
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
| Borders (muted gold) | `--line #3D362A`, strong `--line-strong #6E5F43` |
| Main text (warm off-white) | `--text #F5EFE3` |
| Secondary text | `--muted #CBC0AA` |
| Accent / links / focus (champagne gold) | `--accent #D9B36A`, focus `--focus-color #E8CC8A` |
| Primary action | `--primary #D4AF5F` (hover `#E3C078`) with `--accent-dark #1A1408` label |
| Historical price | `--price #E3C078`; deep gold `--gold #C9A24B` (logo, step rules) |
| Semantic | `--green #A9C79B` (matched), `--warn #EEA26B` (unknown/warning) |
| States | `--selected-bg`/`--different-bg #332B1A`, `--bubble-bg #2A2417`, `--toast-bg #262016` |

Contrast (WCAG, computed; asserted in `tests/theme.test.mjs`): text
12.2–17.3:1, muted 7.8–11.0:1, gold accent 7.1–10.0:1, price 8.0–11.4:1,
green 7.6:1+, warn 6.7:1+ across all surfaces; primary-button label
8.8:1 (hover 10.5:1). All text pairs ≥ AA, most ≥ AAA.

- Keep the ShopSmart monogram shape; the bag is deep gold `#C9A24B` with an off-white sparkle, favicons regenerated via `npm run brand` on `#0B0A08`. Nunito Sans Variable is the UI face, with native Georgia as the editorial welcome heading. No extra fonts or remote font dependency.
- Use 7–13px radii, clear borders, 44px primary/touch controls, and restrained opaque panels. Prices, quantities and budget controls use tabular numbers.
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
