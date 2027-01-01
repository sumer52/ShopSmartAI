# Generative UI spec — 2026-01-01

Extends the existing `ui_plan` contract. Nothing was replaced: all
14 original component types keep working with the same shapes, and
10 generative types were added behind the same validation path.

## How it works

1. Backend planner (`backend/ui_plan.py: build_ui_plan`) proposes
   components from structured state only. Model text can never add a
   component, product, price or chart point.
2. Backend validator (`validate_ui_plan`) checks the registry:
   known type, Pydantic schema (`COMPONENT_SCHEMAS`), intent
   allowlist, and the real-data gate for that component.
3. Frontend validator (`frontend/shopping-ui.js: validateUiPlan`)
   re-checks everything against data actually on the message.
   Unknown types are dropped; interactive components render only on
   the latest message; greeting turns never show commerce UI.
4. Renderer (`frontend/app.js: renderComponent`) builds DOM with
   `textContent` only. All component text is sanitised first
   (`sanitize_text` / `sanitizeText`): no HTML, no script URLs, no
   event handlers, https-only links without credentials.
5. Every component has a plain-text fallback
   (`plain_text_fallback` / `plainTextFallback`) used for copy,
   share, download and screen-reader text.

Machine-readable registry + JSON schemas: `ui_plan.component_schema()`.

## Component inventory

| Component | Category | Interactive | Real-data gate |
|---|---|---|---|
| text | content | no | non-empty text |
| markdown | content | no | safe markdown subset |
| product_cards | products | no | ≥1 validated product id |
| product_carousel | products | no | ≥2 validated product ids |
| product_grid | products | no | ≥2 validated product ids |
| image_gallery | products | no | ≥1 https image, validated product |
| variant_selector | products | yes | ≥1 group, ≥2 real options each |
| budget_slider | input | yes | finite min < max, budget unknown |
| category_selector | input | yes | ≥1 category |
| filter_chips | input | yes | ≥1 chip |
| filter_form | input | yes | 1–8 typed fields; choice fields need options |
| quick_replies | input | yes | 1–4 unique replies |
| clarification | input | yes | exactly one question |
| comparison_table | data | no | ≥2 validated products with rows |
| data_table | data | yes (sort/filter) | ≥1 column, ≥1 row, cell keys ⊆ columns |
| spec_table | data | no | ≥1 spec row |
| chart | data | no | see chart rules below |
| review_summary | reviews | no | review payload or text |
| pros_cons | reviews | no | ≥1 pro or con, ≤4 each |
| source_freshness | trust | no | ≥1 source, freshness ∈ historical/live/observed/unknown |
| purchase_links | commerce | yes | validated product or https link |
| share_conversation | actions | yes | ≥1 action; copy_link needs a real https URL |
| empty_state | state | no | no products, no clarification |
| error_state | state | no | error message |

## Chart rules (real data only)

- **bar** — ≥2 real numeric points (e.g. saved prices of shown
  products). Labelled with source + freshness; historical prices say so.
- **spec** — one product, ≥3 real numeric specs. Note says units differ.
- **radar** — ≥2 products sharing ≥3 numeric spec axes. Values are
  scaled 0–100 against the best in the set and labelled "relative …
  not a test score". Mismatched axes or out-of-range values are rejected.
- **line** — only from dated price history: ≥2 points, ≥2 distinct
  ISO dates, named source. No history → no chart, never a flat or
  invented trend.
- **sentiment** — only when the review-evidence gate allows a summary
  (`evidence_gate.summary_allowed is True`, ≥5 usable reviews from
  ≥2 sources). Otherwise the review summary shows "not enough
  reviews" and no chart is emitted.

Builders (`bar_chart_from_products`, `radar_chart_from_products`,
`spec_chart_from_product`, `line_chart_from_history`,
`sentiment_chart_from_reviews`) return `None` instead of inventing
data. Validators reject fake points (non-numeric, negative sentiment,
undated line points, ungated sentiment) on both sides.

## Tables

`data_table` is sortable (click a column; numeric-aware), filterable
(text filter with row count), sticky first column + sticky header,
and highlights differing cells. Comparison answers emit both the
existing `comparison_table` and a `data_table` built from the same
rows, so nothing is lost if one renderer is unavailable.

## Products, forms, reviews, trust, share

- **Carousel/grid** are layout variants of product cards; same
  validated ids, scroll-snap carousel on narrow screens.
- **Gallery** uses only https images of a validated product, with
  thumbnails and alt text.
- **Variant selector** shows only recorded variants (colours/sizes);
  applying sends a normal chat message — no silent state change.
- **Filter form** fields are typed (`select`, `radio`, `checkbox`,
  `range`, `text`), capped at 8, options come from real facets/
  categories. Submit sends a plain-language chat message.
- **Pros/cons** come from saved specs/rating/review-count gaps, ≤4
  each, plain headings ("Good points" / "Watch out").
- **Source/freshness** names where data came from and how old it is
  ("My saved product list · old saved prices"). Live is claimed only
  for an explicit live source.
- **Share conversation** offers copy answer, copy link (only with a
  real https share URL — never invented), native share, and download
  as text. Shared text is the plain-text fallback.

## Intent → component mapping

`INTENT_COMPONENTS` in `backend/ui_plan.py` is the source of truth.
Summary:

| Intent | Components (in order) |
|---|---|
| greeting | text, category_selector, quick_replies, share |
| general_conversation | text, markdown, quick_replies, share |
| general_knowledge | text, markdown, source_freshness, quick_replies, share |
| product_education | text, markdown, spec_table, chart, source_freshness, quick_replies, share |
| category_discovery | text, category_selector, product_grid, quick_replies, share |
| search | text, filter_chips, filter_form, budget_slider, cards/carousel/grid, chart, data_table, source_freshness, empty_state, quick_replies, share |
| recommendation | text, filter_chips, filter_form, cards/carousel/grid, chart, comparison_table, data_table, pros_cons, source_freshness, quick_replies, share |
| comparison | text, comparison_table, data_table, chart, cards, pros_cons, source_freshness, quick_replies, share |
| budget_modification | text, budget_slider, filter_form, cards/grid, chart, quick_replies, share |
| brand_preference / brand_exclusion | text, filter_chips, filter_form, cards/grid, quick_replies, share |
| spec_filtering | text, filter_chips, filter_form, cards/grid, chart, data_table, quick_replies, share |
| product_reference | text, cards, image_gallery, variant_selector, spec_table, pros_cons, review_summary, chart, source_freshness, purchase_links, quick_replies, share |
| review_analysis | text, review_summary, chart (sentiment, gated), pros_cons, cards, source_freshness, quick_replies, share |
| purchase_assistance | text, cards, variant_selector, purchase_links, source_freshness, quick_replies, share |
| correction | text, clarification, filter_chips, cards/grid, quick_replies, share |
| feedback | text, cards/grid, quick_replies, share |
| unsupported | text, clarification, category_selector, quick_replies, share |

Auto-emitted today (conservative, data-gated): comparison →
data_table + radar/bar chart; product_reference → gallery, variants,
pros_cons, spec chart; review_analysis → sentiment chart when gated;
any product answer → source_freshness + share. Carousel/grid and
filter_form are emitted when the caller asks (`layout=`), so default
chat stays short and readable.

## Schema (example)

```json
{
  "response_type": "comparison",
  "intent": "comparison",
  "budget_known": true,
  "components": [
    {"type": "text"},
    {"type": "comparison_table", "product_ids": ["1", "2"]},
    {"type": "data_table", "title": "Compare side by side",
     "columns": [{"key": "detail", "label": "Detail", "sortable": true},
                 {"key": "p0", "label": "Alpha Phone", "sortable": true}],
     "rows": [{"cells": {"detail": "Saved price", "p0": "₹10,000"}}],
     "sortable": true, "filterable": true,
     "sticky_first_column": true, "highlight_differences": true},
    {"type": "chart", "chart_kind": "radar",
     "title": "Details compared (relative)", "unit": "% of best here",
     "series": [{"label": "Alpha Phone", "points": [
       {"label": "RAM", "value": 66.7, "product_id": "1"}]}],
     "source": "My saved product list", "freshness": "historical",
     "note": "100 means best in this set. It is not a test score."},
    {"type": "source_freshness", "sources": [
      {"label": "My saved product list", "freshness": "historical"}]},
    {"type": "share_conversation",
     "actions": ["copy_text", "download_text"], "share_url": null}
  ]
}
```

Full JSON schemas per component: `component_schema()['components'][name]['schema']`
(Pydantic `model_json_schema`, `extra='forbid'`).

## Prompt-injection and safety

- Component types and keys are allowlisted (`sanitize_component`);
  injected fields (`onclick`, `html`, …) are dropped.
- Text is stripped of tags, `javascript:`/`data:` URLs, event
  handlers and control characters; markdown links survive only as
  https links. Rendering uses `textContent` throughout.
- Product ids in components must be in the validated product set;
  text mentioning a product never creates a card or chart point.
- URLs must be https without credentials (gallery, sources, share,
  purchase links).

## Limitations (honest)

- No live retailer data exists, so prices/charts are historical and
  labelled as such; there is no price-history series in the catalog
  today, so line charts will not appear until real history is stored.
- Sentiment charts will rarely appear: the review gate needs ≥5
  usable reviews from ≥2 sources, which the current catalog seldom has.
- Radar is relative to the shown set, not a benchmark; spec bars mix
  units and say so.
- Share link requires a real share URL from the caller; by default
  only copy/download of the plain-text answer is offered.
- Filter form / variant apply go through a normal chat message, so
  they inherit chat parsing limits instead of a structured action API.
- Charts are DOM/SVG with a text alternative, not a charting library;
  no zoom, tooltips or animation beyond CSS.
