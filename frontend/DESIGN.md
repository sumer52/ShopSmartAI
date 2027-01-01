# ShopSmart AI — design system

**Design direction:** an editorial shopping desk in light ivory +
muted antique gold (user chose light 2026-12-31, replacing the dark
premium black theme chosen 2026-12-30; the borderless quiet layout and
faint warm lighting from that day are retained). Ivory canvas, white
surfaces, soft warm-grey raised tones, near-black text, one desaturated
bronze-gold accent, and no visible borders: cards, chips, inputs,
sidebar, compare table, dialogs and buttons separate by surface
contrast, spacing and soft warm shadow, lit by a very subtle warm
ambient glow (top/hero), gentle card hover light and a quiet composer
glow. Solid colours only apart from that low-alpha lighting wash; no
neon or decorative gradients. Gold is an accent, not a highlight: it
never outlines selected/compare/wishlist states (tinted fill + accent
text + weight + check label instead) and the primary button is a soft
antique fill with a near-black label. It uses actual catalog
photography rather than generated product images. Light is the only
scheme (`color-scheme: light`, `theme-color #FAF7F0`); there is no dark
mode — every colour flows through the tokens below.

## Visual tokens

| Role | Token |
|---|---|
| Canvas (light ivory) | `--bg #FAF7F0` |
| Navigation rail (soft warm grey) | `--rail #F3EEE2` |
| Product / dialog / composer surface | `--surface` / `--composer-bg #FFFFFF`, toast `--toast-bg #FFFDF8` |
| Elevated interaction / hover | `--raised #F2ECDF` / `--raised-hover #E9DFC9` (skeleton uses raised-hover) |
| Borders (removed; near-surface tints only) | `--line #E7DECB`, `--line-strong #D9CBAE`; components set `border-color:transparent` and rely on elevation |
| Main text (near-black) | `--text #171410` |
| Secondary text | `--muted #554D3F` |
| Accent / links / focus (muted bronze-gold) | `--accent #6E5A38`, focus `--focus-color #6E5A38` |
| Primary action (soft antique fill) | `--primary #CBB995` (hover deepens to `#BFA87F`) with `--accent-dark #1A1408` label |
| Historical price | `--price #655231`; antique gold `--gold #97835E` (step rules, active markers) |
| Semantic | `--green #3C5F3A` (matched), `--warn #8A4F24` (unknown/warning) |
| States | `--selected-bg`/`--different-bg #EFE3C8` (warm tint, no ring), `--bubble-bg #F0E7D3`, `--photo-bg #F4EFE4`, `--img-bg #FFFFFF` |
| Shadow / scrim / backdrop | soft warm brown `#6B5A3A` at 9–18% alpha (never black); scrim `#453D3066`, dialog backdrop `#453D30A6` |

Contrast (WCAG, computed across bg/rail/surface/raised/raised-hover/
selected/bubble/toast/composer/photo; asserted in
`tests/theme.test.mjs`, which also caps gold HSL saturation ≤40% and
asserts every surface token is light, luminance >0.7): text
13.9–18.4:1, muted 6.3–8.3:1, accent/focus 5.0–6.6:1, price
5.7–7.5:1, green 5.5–7.3:1, warn 4.9–6.5:1; primary-button label
9.5:1 (hover 8.0:1); focus ring ≥5.0:1 on every surface (non-text AA
is 3:1) — the 2px focus ring stays fully visible without borders,
composer/hero focus is a blurred warm glow, inputs read as raised/
inset wells, and compare/spec rows separate by warm zebra tint
(different-cell tint wins). Border tokens are asserted near-surface
(<1.5–1.9:1 vs surfaces) so outlines cannot creep back. All text
pairs ≥ AA.

- Keep the ShopSmart monogram shape; the bag gold deepened to `#9C7A38` (3.7:1 on ivory, 4.0:1 on white; mark only, UI gold tokens are the muted palette above) with a near-white `#FFFDF7` sparkle. `scripts/brand.mjs` generates favicons on ivory `#FAF7F0`; run `npm run brand` to refresh the PNG/ICO favicons after this theme change. Nunito Sans Variable is the UI face, with native Georgia as the editorial welcome heading. No extra fonts or remote font dependency.
- Use 7–13px radii, no visible borders (surface contrast + soft shadow + spacing), 44px primary/touch controls, and restrained opaque panels. Lighting is CSS-only and faint: warm ambient/hero glow, hover light on cards/tiles/prompts, composer glow at rest and on focus; it stops under reduced-motion, balanced/reduced motion profiles and the quiet-motion toggle. Prices, quantities and budget controls use tabular numbers.
- Desktop: collapsible left rail, fluid central conversation and collapsible right shopping brief. Tablet: right drawer. Small mobile: both drawers, native conversation scrolling, sticky composer. All account, catalog, detail, saved, recent, data-source, image, voice, size and review surfaces use the same native dialog.
- Welcome is composer + prompt grid (gift/bundle as prompt chips) + categories + recently viewed only. Trust/how-it-works/privacy copy lives in the Catalog & data sources dialog; one price-honesty line sits under the composer. Render only real API-returned records, historical prices and source attribution.
- Use source photos in a native CSS scroll-snap gallery with explicit previous/next buttons, live image count, image expansion, zoom and back-to-details. Keep full source titles and photo credits.
- Save/compare update only the tapped card (heart liquid-fill + pop, optimistic with rollback on persistence failure; no toast, no full rerender) and announce via the live region. Compare selection also lives in a bottom tray/sheet (velocity drag, Back/Esc collapse, app stack recedes) so it is visible when the brief is hidden. Use native dialogs, semantic headings, aria-pressed, visible focus, labelled forms and inert sibling regions during mobile drawers and the expanded sheet.

## Motion

- Motion mini handles latest-message and initial welcome entrance, between 120 and 240ms; CSS handles button feedback, stateful hover, drawers, dialogs, filter chips, focus, loading and toast.
- An inert fixed ambient layer uses faint warm lighting only (grain removed 2026-12-31; no external image, GPU engine, canvas or WebGL). Motion quality is decided silently from OS reduced-motion, pointer type and device constraints; settings keeps one quiet Reduce-motion toggle.
- Premium audit (2026-12-31, premium-site-audit-skill, MIT; see `docs/PREMIUM_SITE_AUDIT_2026-12-31.md`, 15/24 → 23/24): enter easing `cubic-bezier(.22,1,.36,1)`, press 120ms / menu 200ms / dialog+list 280ms, exits faster; undo toasts for local clears, dialog outside-click close, guarded View Transitions, skeleton cards, eased compare count. All new motion stops under reduced motion.
- Feel plan (2026-12-31, `docs/FEEL_PLAN_2026-12-31.md`): spring easing `cubic-bezier(.22,1.36,.36,1)`, press scale .97, transform/opacity-only motion, Send morphs to Stop in one button, one thread progress surface with delayed skeleton and ticking elapsed, shared-element product photo via View Transitions with instant scroll/focus-restoring fallback, hold-to-delete with keyboard alternative and deferred server delete + undo. Do not hijack scrolling. Native scrolling and scroll-snap are used for chat, forms and product galleries; no global requestAnimationFrame animation loop.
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
