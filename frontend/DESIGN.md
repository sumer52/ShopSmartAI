# ShopSmart AI — V3.5 design system

**Design direction:** an editorial shopping desk. The dark workspace is deliberately calm, legible and brand-specific. It uses actual catalog photography rather than generated product images.

## Visual tokens

| Role | Token |
|---|---|
| Canvas (warm ink) | `#101816` |
| Navigation | `#141D1A` |
| Product / dialog surface | `#1C2723` |
| Elevated interaction | `#293832` |
| Main text (paper) | `#F3EFE7` |
| Secondary text | `#B9C5BD` |
| Focus / links (botanical) | `#9AD4B4` |
| Primary action | `#A4D8B5` on `#102219` |
| Historical price (warm gold) | `#E6BC83` |

- Keep the original ShopSmart monogram/favicon; Nunito Sans Variable is the UI face, with native Georgia as the editorial welcome heading. No extra fonts or remote font dependency.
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
