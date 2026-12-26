---
name: "ShopSmart AI"
description: "A precision dark-first conversational AI shopping and comparison design system built for clarity, explainable recommendations, and distraction-free decision-making."
---

## Overview

ShopSmart AI is a personalized AI shopping and comparison assistant ("Your Preferences. Smarter Decisions."). The interface is intentionally minimalist, analytical, and calm—more like a trusted technical consultant than a promotional marketplace. It prioritizes conversational flow, structured product comparisons, and transparent preference tracking over decorative chrome, cart badges, or urgent retail banners.

The visual direction pairs deep obsidian-slate surfaces with crisp periwinkle-indigo accents, geometric **Wix Madefor Display** headings, legible **Radio Canada Big** conversational copy, and **Source Code Pro** specification figures.

## Colors

The palette is anchored in the user's dark-first specification: a deep `#0B0D12` canvas, `#101319` navigation rails, `#181C24` elevated cards, and `#818CF8` primary accent, supported by semantic status roles (`#22C55E` success, `#F59E0B` warning) and neutral tonal steps for borders and hover states.

- **Canvas & Surfaces:** Step outward gently from `#0B0D12` (main conversation) to `#101319` (sidebars) and `#181C24` (cards, tables, composer) without heavy drop shadows.
- **Primary Accent (`#818CF8`):** Reserved for primary actions, active preference chips, match score indicators, and focus rings. Paired with `#0B0D12` text (`on-primary`) for high WCAG AA contrast.
- **Semantic Status:** `#22C55E` (Success) marks "Best Match" verdicts, satisfied requirements, and strong value; `#F59E0B` (Warning) marks trade-offs, limitations, and budget cautions.

```yaml
colors:
  background: "#0B0D12"
  on-background: "#F5F5F7"
  sidebar: "#101319"
  on-sidebar: "#F5F5F7"
  surface: "#181C24"
  on-surface: "#F5F5F7"
  surface-elevated: "#2C3039"
  on-surface-elevated: "#F5F5F7"
  on-surface-muted: "#9CA3AF"
  outline: "#434750"
  outline-subtle: "#2C3039"
  primary: "#818CF8"
  on-primary: "#0B0D12"
  primary-hover: "#9BA4FF"
  primary-container: "#292D54"
  on-primary-container: "#E0E0FF"
  success: "#22C55E"
  on-success: "#002109"
  success-container: "#003915"
  on-success-container: "#C5FFC9"
  warning: "#F59E0B"
  on-warning: "#2A1700"
  warning-container: "#472A00"
  on-warning-container: "#FFDDB8"
  error: "#FF5449"
  on-error: "#410002"
  error-container: "#690005"
  on-error-container: "#FFDAD6"
```

## Typography

Three Google Fonts establish clear hierarchy between editorial guidance, conversational reading, and technical specifications:

- **Headings (`Wix Madefor Display`):** Used for welcome headlines, product titles, verdict banners, and section headers.
- **Body & UI (`Radio Canada Big`):** Used for AI explanations, chat messages, preference controls, and navigation labels.
- **Specifications (`Source Code Pro`):** Used for prices, match percentages, battery hours, RAM/CPU specs, and comparison metrics with `tabular-nums`.

```yaml
typography:
  display-lg:
    fontFamily: "Wix Madefor Display"
    fontSize: 40px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Wix Madefor Display"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Wix Madefor Display"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Wix Madefor Display"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Wix Madefor Display"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Radio Canada Big"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Radio Canada Big"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Radio Canada Big"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Radio Canada Big"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Radio Canada Big"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Radio Canada Big"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-lg:
    fontFamily: "Source Code Pro"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: -0.2px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
```

## Layout & Spacing

Desktop uses a three-zone conversational workspace: a collapsible 260px left navigation sidebar (`#101319`), a centered fluid conversation column (`max-w-3xl` to `max-w-4xl` on `#0B0D12`), and a collapsible 300px–320px right contextual preference & shortlist panel (`#101319`). On mobile (`< 768px`), the conversation fills the viewport with a fixed bottom composer, a slide-over left history drawer, and a collapsible preference summary sheet.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 32px
  page-margin: 24px
```

## Elevation & Depth

Elevation is communicated through tonal surface stepping (`#0B0D12` -> `#101319` -> `#181C24` -> `#2C3039`) paired with subtle `1px` `outline-subtle` (`#2C3039`) borders. Heavy drop shadows, neon glow blobs, and decorative gradients are avoided so product data and comparison tables remain effortlessly scannable.

## Shapes

Clean, modern radii keep the interface approachable yet structured: pills (`9999px`) for interactive preference chips and status badges, `12px` (`md`) for buttons and inputs, and `16px` (`lg`) for product recommendation cards, comparison tables, and the central composer.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 20px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are crisp and understated (`100ms`–`200ms` ease-out) for button states, chip toggles, and card expansions. Streaming text and typing indicators use subtle opacity shifts without distracting loops.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Objective, helpful, transparent, and concise. Explains *why* a product fits or where it compromises without sales hype.
- **Capitalisation:** Sentence case for conversational prompts, headings, and explanations; concise verb-first labels for actions (`Save Product`, `Compare`, `View Details`, `New Chat`).
- **Numbers & Specs:** Always use `tabular-nums` in `JetBrains Mono` for prices (`₹54,990`), match scores (`94% Match`), and technical specs (`16GB LPDDR5`, `11.5h battery`). Never fabricate prices or ratings.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
