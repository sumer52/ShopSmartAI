"""Validated UI plans (Generative UI spec, 2026-01-01).

Only structured, validated inputs control the UI: unvalidated model
text can never add product cards, sliders, tables or charts. Every
component type is in COMPONENT_REGISTRY with a Pydantic schema, an
intent allowlist, a real-data requirement and a plain-text fallback.
Charts are built only from real numbers (see the chart builders);
a line chart needs dated price history and a sentiment chart needs
the review-evidence gate. See docs/GENERATIVE_UI_2026-01-01.md.
"""
import math
import re
from urllib.parse import urlparse
from backend.intent import INTENTS, CATEGORIES

COMPONENT_TYPES = ('text', 'markdown', 'product_cards', 'budget_slider',
 'category_selector', 'filter_chips', 'quick_replies', 'comparison_table',
 'spec_table', 'review_summary', 'clarification', 'empty_state',
 'error_state', 'purchase_links',
 # Generative UI extension (2026-01-01); old types keep working.
 'chart', 'data_table', 'product_carousel', 'product_grid',
 'image_gallery', 'variant_selector', 'filter_form', 'pros_cons',
 'source_freshness', 'share_conversation')

CHART_KINDS = ('bar', 'radar', 'spec', 'line', 'sentiment')
FRESHNESS_KINDS = ('historical', 'live', 'observed', 'unknown')
FORM_FIELD_KINDS = ('select', 'radio', 'checkbox', 'range', 'text')
SHARE_ACTIONS = ('copy_text', 'copy_link', 'native_share', 'download_text')

# Registry: one entry per component. `requires` is the real-data gate a
# component must pass before it may render; `fallback` is how it reads
# as plain text (copy/share/screen-reader/no-JS).
def _reg(category, intents, requires, fallback, interactive=False, props=()):
    return {'version': 1, 'category': category, 'intents': tuple(intents),
            'requires': requires, 'fallback': fallback,
            'interactive': interactive, 'props': tuple(props)}

_ALL = ('greeting', 'general_conversation', 'general_knowledge',
        'product_education', 'category_discovery', 'search',
        'recommendation', 'comparison', 'budget_modification',
        'brand_preference', 'brand_exclusion', 'spec_filtering',
        'product_reference', 'review_analysis', 'purchase_assistance',
        'correction', 'feedback', 'unsupported')
_SHOP = ('search', 'recommendation', 'comparison', 'budget_modification',
         'brand_preference', 'brand_exclusion', 'spec_filtering',
         'product_reference', 'review_analysis', 'purchase_assistance',
         'correction', 'feedback')
COMPONENT_REGISTRY = {
 'text': _reg('content', _ALL, 'non-empty text', 'the text itself',
              props=('content',)),
 'markdown': _reg('content', _ALL, 'non-empty safe markdown',
                  'markdown source as text', props=('content',)),
 'product_cards': _reg('products', _SHOP, '>=1 validated product id',
                       'numbered product list', props=('product_ids',)),
 'product_carousel': _reg('products', _SHOP, '>=2 validated product ids',
                          'numbered product list', props=('product_ids', 'title')),
 'product_grid': _reg('products', _SHOP + ('category_discovery',), '>=2 validated product ids',
                      'numbered product list', props=('product_ids', 'title')),
 'image_gallery': _reg('products', _SHOP,
                       '>=1 https image for a validated product',
                       'image alt text list',
                       props=('product_id', 'images', 'title')),
 'variant_selector': _reg('products', _SHOP,
                          '>=1 group with >=2 real variant options',
                          'variant options as text', interactive=True,
                          props=('product_id', 'groups', 'title')),
 'budget_slider': _reg('input', _SHOP, 'finite min < max, budget unknown',
                       'budget question', interactive=True,
                       props=('category', 'min', 'max')),
 'category_selector': _reg('input', _ALL, '>=1 category option',
                           'category list', interactive=True,
                           props=('options',)),
 'filter_chips': _reg('input', _SHOP, '>=1 filter chip', 'filter list',
                      interactive=True, props=('chips', 'options')),
 'filter_form': _reg('input', _SHOP, '1-8 typed fields with real options',
                     'field labels and options', interactive=True,
                     props=('fields', 'title', 'submit_label')),
 'quick_replies': _reg('input', _ALL, '1-4 unique replies', 'reply list',
                       interactive=True, props=('replies', 'options')),
 'clarification': _reg('input', _ALL, 'exactly one question',
                       'the question', interactive=True,
                       props=('field', 'question', 'options')),
 'comparison_table': _reg('data', ('comparison', 'recommendation', 'search'),
                          '>=2 validated products with rows',
                          'rows as label: values lines',
                          props=('product_ids',)),
 'data_table': _reg('data', _SHOP, '>=1 column and >=1 row of real cells',
                    'rows as label: values lines', interactive=True,
                    props=('title', 'columns', 'rows', 'sortable',
                           'filterable', 'sticky_first_column',
                           'highlight_differences')),
 'spec_table': _reg('data', _SHOP + ('product_education',), '>=1 spec row', 'label: value lines',
                    props=('product_ids', 'rows', 'title')),
 'chart': _reg('data', _SHOP + ('product_education',),
               'real numeric points; line needs dated history; '
               'sentiment needs the review gate',
               'series points as label: value lines',
               props=('chart_kind', 'title', 'unit', 'series', 'source',
                      'freshness', 'note', 'review_gate')),
 'review_summary': _reg('reviews', ('review_analysis', 'product_reference',
                                    'recommendation', 'comparison'),
                        'review payload or text', 'review message',
                        props=('product_ids', 'data', 'text')),
 'pros_cons': _reg('reviews', _SHOP, '>=1 pro or con from saved details',
                   'Good points / Watch out lists',
                   props=('product_id', 'pros', 'cons', 'title')),
 'source_freshness': _reg('trust', _ALL, '>=1 source with freshness kind',
                          'source and freshness lines',
                          props=('sources', 'title')),
 'purchase_links': _reg('commerce', ('purchase_assistance', 'product_reference',
                                     'recommendation', 'search', 'comparison'),
                        'validated product or https link', 'link list',
                        interactive=True, props=('product_ids', 'links')),
 'share_conversation': _reg('actions', _ALL,
                            '>=1 share action; copy_link needs https URL',
                            'the conversation text', interactive=True,
                            props=('actions', 'share_url', 'title')),
 'empty_state': _reg('state', ('search', 'recommendation'),
                     'no products and no clarification', 'the message',
                     props=('category', 'content', 'message')),
 'error_state': _reg('state', _ALL, 'error message', 'the message',
                     props=('message', 'content')),
}

# Intent -> components the planner may emit for that intent, in order.
INTENT_COMPONENTS = {
 'greeting': ('text', 'category_selector', 'quick_replies',
              'share_conversation'),
 'general_conversation': ('text', 'markdown', 'quick_replies',
                          'share_conversation'),
 'general_knowledge': ('text', 'markdown', 'source_freshness',
                       'quick_replies', 'share_conversation'),
 'product_education': ('text', 'markdown', 'spec_table', 'chart',
                       'source_freshness', 'quick_replies',
                       'share_conversation'),
 'category_discovery': ('text', 'category_selector', 'product_grid',
                        'quick_replies', 'share_conversation'),
 'search': ('text', 'filter_chips', 'filter_form', 'budget_slider',
            'product_cards', 'product_carousel', 'product_grid', 'chart',
            'data_table', 'source_freshness', 'empty_state',
            'quick_replies', 'share_conversation'),
 'recommendation': ('text', 'filter_chips', 'filter_form',
                    'product_cards', 'product_carousel', 'product_grid',
                    'chart', 'comparison_table', 'data_table', 'pros_cons',
                    'source_freshness', 'quick_replies',
                    'share_conversation'),
 'comparison': ('text', 'comparison_table', 'data_table', 'chart',
                'product_cards', 'pros_cons', 'source_freshness',
                'quick_replies', 'share_conversation'),
 'budget_modification': ('text', 'budget_slider', 'filter_form',
                         'product_cards', 'product_grid', 'chart',
                         'quick_replies', 'share_conversation'),
 'brand_preference': ('text', 'filter_chips', 'filter_form',
                      'product_cards', 'product_grid', 'quick_replies',
                      'share_conversation'),
 'brand_exclusion': ('text', 'filter_chips', 'filter_form',
                     'product_cards', 'product_grid', 'quick_replies',
                     'share_conversation'),
 'spec_filtering': ('text', 'filter_chips', 'filter_form', 'product_cards',
                    'product_grid', 'chart', 'data_table', 'quick_replies',
                    'share_conversation'),
 'product_reference': ('text', 'product_cards', 'image_gallery',
                       'variant_selector', 'spec_table', 'pros_cons',
                       'review_summary', 'chart', 'source_freshness',
                       'purchase_links', 'quick_replies',
                       'share_conversation'),
 'review_analysis': ('text', 'review_summary', 'chart', 'pros_cons',
                     'product_cards', 'source_freshness', 'quick_replies',
                     'share_conversation'),
 'purchase_assistance': ('text', 'product_cards', 'variant_selector',
                         'purchase_links', 'source_freshness',
                         'quick_replies', 'share_conversation'),
 'correction': ('text', 'clarification', 'filter_chips', 'product_cards',
                'product_grid', 'quick_replies', 'share_conversation'),
 'feedback': ('text', 'product_cards', 'product_grid', 'quick_replies',
              'share_conversation'),
 'unsupported': ('text', 'clarification', 'category_selector',
                 'quick_replies', 'share_conversation'),
}

try:
    from pydantic import BaseModel, ConfigDict, Field
    class UiComponent(BaseModel):
        """Typed AG-UI-style component; extra payload keys are allowed."""
        model_config = ConfigDict(extra='allow')
        type: str
    class UiPlan(BaseModel):
        model_config = ConfigDict(extra='allow')
        response_type: str
        intent: str
        budget_known: bool = False
        components: list[UiComponent] = Field(min_length=1)
        error: str | None = None
except Exception:  # pragma: no cover - pydantic ships with FastAPI
    UiPlan = None

_NO_CARDS = {'greeting', 'general_conversation', 'general_knowledge',
             'product_education', 'category_discovery', 'unsupported'}
_CARD_INTENTS = {'search', 'recommendation', 'comparison', 'product_reference',
 'purchase_assistance', 'review_analysis', 'spec_filtering',
 'brand_preference', 'brand_exclusion', 'budget_modification', 'correction',
 'feedback'}

def _valid_products(products):
    valid, seen = [], set()
    for product in products or []:
        if isinstance(product, dict) and product.get('id') is not None \
                and product.get('id') not in seen:
            seen.add(product['id'])
            valid.append(product)
    return valid

def _quick_replies(intent, state, products, choices, clarification):
    replies = []
    for choice in choices or []:
        if isinstance(choice, str) and choice.strip() \
                and choice.strip() not in replies:
            replies.append(choice.strip())
    if replies:
        return replies[:4]
    if clarification:
        return []
    if len(products) >= 2:
        replies = ['Compare products 1 and 2', 'Show cheaper alternatives',
                   'Show five more products']
    elif len(products) == 1:
        replies = ['Buy the first one', 'Reviews of the first one',
                   'Show cheaper alternatives']
    elif intent in ('search', 'recommendation') and state.get('category') \
            and state.get('budget_max') is None:
        replies = [f"Show {state['category']} with no budget limit"]
    elif intent == 'greeting':
        replies = ['Show laptops under ₹60,000', 'Show smartphones under ₹20,000']
    return list(dict.fromkeys(replies))[:4]

def build_ui_plan(intent, state, products=None, comparison=None,
                  clarification=None, error=None, choices=None,
                  budget_known=False, review_insights=None, sources=None,
                  share=None, price_history=None, layout=None,
                  refinements=None):
    state = state if isinstance(state, dict) else {}
    intent = intent if intent in INTENTS else 'unsupported'
    valid = _valid_products(products)
    comp_products = _valid_products(
        comparison.get('products') if isinstance(comparison, dict) else comparison)
    components = [{'type': 'text'}]
    if error:
        components.append({'type': 'error_state', 'message': str(error)})
    if clarification:
        field = clarification.get('field') if isinstance(clarification, dict) else None
        question = clarification.get('question') if isinstance(clarification, dict) \
            else str(clarification)
        components.append({'type': 'clarification', 'field': field,
                           'question': question,
                           'options': [c for c in (choices or [])
                                       if isinstance(c, str)][:4]})
        if field == 'category' and not state.get('category'):
            components.append({'type': 'category_selector',
                               'options': list(CATEGORIES)})
        if field == 'budget' and not budget_known:
            components.append({'type': 'budget_slider',
                               'category': state.get('category'),
                               'min': state.get('budget_min'),
                               'max': state.get('budget_max')})
    if intent == 'category_discovery' and not clarification:
        components.append({'type': 'category_selector',
                           'options': list(CATEGORIES)})
    chips = []
    if state.get('category'):
        chips.append(str(state['category']))
    if state.get('budget_max') is not None:
        chips.append(f"Under ₹{state['budget_max']:,.0f}")
    chips += [str(b) for b in state.get('preferred_brands') or []]
    chips += [f"Not {b}" for b in state.get('excluded_brands') or []]
    chips += [f"{str(p).title()} priority"
              for p in state.get('priorities') or []]
    if chips and intent in _CARD_INTENTS:
        chips = list(dict.fromkeys(chips))[:8]
        components.append({'type': 'filter_chips', 'chips': chips,
                           'options': chips})
    if len(comp_products) >= 2 and intent == 'comparison':
        components.append({'type': 'comparison_table',
                           'product_ids': [p['id'] for p in comp_products]})
    elif valid and intent in _CARD_INTENTS and intent not in _NO_CARDS \
            and not error:
        list_type = layout if layout in ('product_carousel', 'product_grid') \
            and len(valid) >= 2 else 'product_cards'
        components.append({'type': list_type,
                           'product_ids': [p['id'] for p in valid]})
        if intent == 'product_reference' and len(valid) == 1:
            components.append({'type': 'spec_table',
                               'product_ids': [valid[0]['id']]})
    if intent == 'review_analysis' and not error:
        components.append({'type': 'review_summary',
                           'product_ids': [p['id'] for p in valid]})
    if intent == 'purchase_assistance' and valid and not error:
        links = [{'product_id': p['id'], 'url': p['product_url']}
                 for p in valid
                 if isinstance(p.get('product_url'), str)
                 and p['product_url'].startswith(('http://', 'https://'))]
        components.append({'type': 'purchase_links',
                           'product_ids': [p['id'] for p in valid],
                           'links': links})
    if products is not None and not valid and not error and not clarification \
            and intent in ('search', 'recommendation'):
        components.append({'type': 'empty_state',
                           'category': state.get('category')})
    # Generative UI additions: only when real data backs them.
    if not error and intent not in _NO_CARDS:
        comp_items = comp_products or valid
        if intent == 'comparison' and len(comp_items) >= 2:
            table = data_table_from_comparison(comparison)
            if table:
                components.append(table)
            chart = radar_chart_from_products(comp_items) \
                or bar_chart_from_products(comp_items)
            if chart:
                components.append(chart)
        if intent == 'product_reference' and len(valid) == 1:
            for extra in (gallery_from_product(valid[0]),
                          variants_from_product(valid[0]),
                          pros_cons_from_product(valid[0]),
                          spec_chart_from_product(valid[0])):
                if extra and extra['type'] not in \
                        {c['type'] for c in components}:
                    components.append(extra)
        if intent == 'review_analysis':
            chart = sentiment_chart_from_reviews(review_insights)
            if chart:
                components.append(chart)
        line = line_chart_from_history(price_history)
        if line and 'chart' not in {c['type'] for c in components} \
                and intent in ('product_reference', 'comparison',
                               'recommendation', 'search'):
            components.append(line)
        if layout == 'filter_form' and intent in _SHOP:
            components.append(filter_form_component(state, refinements))
        freshness = source_freshness_component(sources, comp_items)
        if freshness and (sources or comp_items):
            components.append(freshness)
        if share is not None or comp_items:
            share_comp = share_component(share)
            if share_comp:
                components.append(share_comp)
    replies = _quick_replies(intent, state, valid, choices, clarification) \
        if not error else []
    if replies:
        components.append({'type': 'quick_replies', 'replies': replies,
                           'options': replies})
    plan = {'response_type': intent, 'intent': intent,
            'budget_known': bool(budget_known), 'components': components}
    if error:
        plan['error'] = str(error)
    if UiPlan is not None:
        UiPlan.model_validate(plan)  # guardrail: plan stays typed
    return plan

def validate_ui_plan(plan, products=None):
    errors = []
    if not isinstance(plan, dict):
        return False, ['plan must be a dict']
    if UiPlan is not None:
        try:
            UiPlan.model_validate({**plan,
                'response_type': plan.get('response_type') or plan.get('intent') or '',
                'intent': plan.get('intent') or plan.get('response_type') or ''})
        except Exception as exc:
            errors.append(f'plan schema invalid: {exc.__class__.__name__}')
    intent = plan.get('intent') or plan.get('response_type')
    if intent not in INTENTS:
        errors.append(f'unknown intent: {intent!r}')
    components = plan.get('components')
    if not isinstance(components, list) or not components:
        return False, errors + ['components must be a non-empty list']
    types = []
    known_ids = {p['id'] for p in _valid_products(products)} \
        if products is not None else None
    for component in components:
        if not isinstance(component, dict) or not component.get('type'):
            errors.append('empty component')
            continue
        ctype = component['type']
        if ctype not in COMPONENT_TYPES:
            errors.append(f'unknown component type: {ctype!r}')
            continue
        if ctype in types:
            errors.append(f'duplicate component: {ctype}')
        types.append(ctype)
        if ctype == 'product_cards':
            ids = component.get('product_ids') or []
            if intent in _NO_CARDS:
                errors.append(f'product_cards not allowed for {intent}')
            if not ids:
                errors.append('product_cards without products')
            if len(ids) != len(set(ids)):
                errors.append('product_cards with duplicate ids')
            if known_ids is not None and not set(ids) <= known_ids:
                errors.append('product_cards ids not in validated products')
        if ctype == 'budget_slider' and plan.get('budget_known'):
            errors.append('budget_slider shown although budget is known')
        if ctype == 'budget_slider':
            lo, hi = component.get('min'), component.get('max')
            if lo is not None and hi is not None and lo > hi:
                errors.append('budget_slider min exceeds max')
            if (lo is not None and lo < 0) or (hi is not None and hi < 0):
                errors.append('budget_slider with negative bound')
        if ctype == 'comparison_table':
            ids = component.get('product_ids') or []
            if len(set(ids)) < 2:
                errors.append('comparison_table needs >=2 distinct products')
            if known_ids is not None and not set(ids) <= known_ids \
                    and products is not None and len(known_ids) >= 2:
                errors.append('comparison_table ids not in validated products')
        if ctype == 'quick_replies':
            replies = component.get('replies') or component.get('options') or []
            if not replies or len(replies) > 4:
                errors.append('quick_replies must have 1-4 replies')
            if len(replies) != len(set(replies)):
                errors.append('quick_replies with duplicates')
            if any(not isinstance(r, str) or not r.strip() for r in replies):
                errors.append('quick_replies with empty reply')
        if ctype == 'empty_state' and intent not in ('search', 'recommendation'):
            errors.append(f'empty_state not allowed for {intent}')
        if ctype == 'empty_state' and products:
            errors.append('empty_state although products exist')
        if ctype == 'error_state' and not (plan.get('error')
                                            or component.get('message')):
            errors.append('error_state without an error')
        if ctype == 'filter_chips' and not (component.get('chips')
                                             or component.get('options')):
            errors.append('filter_chips without chips')
        if ctype == 'clarification' and not component.get('question'):
            errors.append('clarification without a question')
        # Generative UI gates: schema + real-data requirements.
        if ctype in COMPONENT_SCHEMAS:
            try:
                COMPONENT_SCHEMAS[ctype].model_validate(
                    {k: v for k, v in component.items()
                     if k in COMPONENT_REGISTRY[ctype]['props']
                     or k == 'type'})
            except Exception:
                errors.append(f'{ctype} schema invalid')
        if ctype in ('product_carousel', 'product_grid'):
            ids = component.get('product_ids') or []
            if len(set(ids)) < 2:
                errors.append(f'{ctype} needs >=2 products')
            if known_ids is not None and not {str(i) for i in ids} <= \
                    {str(i) for i in known_ids}:
                errors.append(f'{ctype} ids not in validated products')
        if ctype == 'chart':
            errors += _chart_errors(component)
        if ctype == 'data_table':
            columns = component.get('columns') or []
            rows = component.get('rows') or []
            if not columns or not rows:
                errors.append('data_table needs columns and rows')
            keys = {c.get('key') for c in columns if isinstance(c, dict)}
            for row in rows:
                cells = row.get('cells') if isinstance(row, dict) else None
                if not isinstance(cells, dict) or not cells:
                    errors.append('data_table row without cells')
                    break
                if not set(cells) <= keys:
                    errors.append('data_table cell key not a column')
                    break
        if ctype == 'image_gallery':
            images = component.get('images') or []
            if not images or any(not sanitize_url(
                    i.get('url') if isinstance(i, dict) else None)
                    for i in images):
                errors.append('image_gallery needs https images')
        if ctype == 'variant_selector':
            groups = component.get('groups') or []
            if not groups or any(len(g.get('options') or []) < 2
                                 for g in groups if isinstance(g, dict)):
                errors.append('variant_selector needs >=2 options per group')
        if ctype == 'filter_form':
            fields = component.get('fields') or []
            if not 1 <= len(fields) <= 8:
                errors.append('filter_form needs 1-8 fields')
            for field in fields:
                if not isinstance(field, dict) \
                        or field.get('kind') not in FORM_FIELD_KINDS:
                    errors.append('filter_form field kind invalid')
                    break
                if field['kind'] in ('select', 'radio', 'checkbox') \
                        and not field.get('options'):
                    errors.append('filter_form choice field needs options')
                    break
                if field['kind'] == 'range' and field.get('min') is not None \
                        and field.get('max') is not None \
                        and field['min'] > field['max']:
                    errors.append('filter_form range min exceeds max')
                    break
        if ctype == 'pros_cons':
            if not (component.get('pros') or component.get('cons')):
                errors.append('pros_cons needs pros or cons')
            if len(component.get('pros') or []) > 4 \
                    or len(component.get('cons') or []) > 4:
                errors.append('pros_cons capped at 4 each')
        if ctype == 'source_freshness':
            rows = component.get('sources') or []
            if not rows or any(not isinstance(r, dict)
                               or r.get('freshness') not in FRESHNESS_KINDS
                               for r in rows):
                errors.append('source_freshness needs labelled sources')
        if ctype == 'share_conversation':
            actions = component.get('actions') or []
            if not actions or not set(actions) <= set(SHARE_ACTIONS):
                errors.append('share_conversation actions invalid')
            if 'copy_link' in actions \
                    and not sanitize_url(component.get('share_url')):
                errors.append('share copy_link needs an https share_url')
    return not errors, errors

def _chart_errors(component):
    errors = []
    kind = component.get('chart_kind')
    if kind not in CHART_KINDS:
        return [f'unknown chart kind: {kind!r}']
    series = component.get('series') or []
    points = [p for s in series if isinstance(s, dict)
              for p in s.get('points') or [] if isinstance(p, dict)]
    if any(_num(p.get('value')) is None for p in points) or not points:
        errors.append('chart points must be real numbers')
    if kind in ('bar', 'spec') and len(points) < 2:
        errors.append(f'{kind} chart needs >=2 points')
    if kind == 'radar':
        if len(series) < 2 or any(len(s.get('points') or []) < 3
                                  for s in series):
            errors.append('radar needs >=2 series with >=3 axes')
        labels = [{p.get('label') for p in s.get('points') or []}
                  for s in series]
        if labels and any(l != labels[0] for l in labels):
            errors.append('radar axes must match across series')
        if any(not 0 <= _num(p.get('value')) <= 100 for p in points
               if _num(p.get('value')) is not None):
            errors.append('radar values must be 0-100 relative')
    if kind == 'line':
        dates = [str(p.get('date') or '') for p in points]
        if len(points) < 2 or len(set(dates)) < 2 or any(
                not re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) for d in dates):
            errors.append('line chart needs >=2 dated history points')
        if not component.get('source'):
            errors.append('line chart needs a history source')
    if kind == 'sentiment':
        gate = component.get('review_gate') or {}
        if gate.get('summary_allowed') is not True:
            errors.append('sentiment chart needs the review gate')
        if any((_num(p.get('value')) or 0) < 0 for p in points):
            errors.append('sentiment values cannot be negative')
    return errors

# ---------------------------------------------------------------------------
# Sanitising: model/user text is data, never markup or instructions.
# ---------------------------------------------------------------------------
_TAG = re.compile(r'<[^>]*>')
_CTRL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_MD_LINK = re.compile(r'\[([^\]]{0,120})\]\(([^)\s]+)\)')

def sanitize_text(value, limit=600):
    """Plain text only: no HTML, no script URLs, no control chars."""
    text = _CTRL.sub('', str(value if value is not None else ''))
    text = _TAG.sub('', text)
    def _link(m):
        url = sanitize_url(m.group(2))
        return f'[{m.group(1)}]({url})' if url else m.group(1)
    text = _MD_LINK.sub(_link, text)
    text = re.sub(r'(?i)\b(?:javascript|data|vbscript)\s*:', '', text)
    text = re.sub(r'(?i)\bon\w+\s*=', '', text)
    return re.sub(r'[ \t]{2,}', ' ', text).strip()[:limit]

def sanitize_url(value):
    """https URL without credentials, or None."""
    try:
        parsed = urlparse(str(value or '').strip())
    except Exception:
        return None
    if parsed.scheme != 'https' or not parsed.hostname \
            or parsed.username or parsed.password:
        return None
    return parsed.geturl()

def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None

def sanitize_component(component):
    """Allowlisted, sanitised copy of one component (or None).

    Unknown types and unknown keys are dropped, so injected fields
    (``onclick``, ``html``, fake product ids in text, ...) can never
    reach the renderer. Data gates are checked in validate_ui_plan.
    """
    if not isinstance(component, dict):
        return None
    ctype = component.get('type')
    if ctype not in COMPONENT_REGISTRY:
        return None
    allowed = set(COMPONENT_REGISTRY[ctype]['props']) | {'type'}
    out = {}
    for key, value in component.items():
        if key not in allowed:
            continue
        out[key] = _sanitize_value(key, value)
    out['type'] = ctype
    return out

def _sanitize_value(key, value):
    if isinstance(value, str):
        if key in ('share_url', 'url'):
            return sanitize_url(value)
        return sanitize_text(value, 2000 if key in ('content', 'message')
                             else 300)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value if math.isfinite(value) else None
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, list):
        return [_sanitize_value(key, v) for v in value[:40]]
    if isinstance(value, dict):
        return {sanitize_text(k, 60): _sanitize_value(k, v)
                for k, v in list(value.items())[:40]
                if not str(k).casefold().startswith(('on', 'html', 'script'))}
    return sanitize_text(value, 300)

def sanitize_plan(plan):
    if not isinstance(plan, dict):
        return None
    components = [c for c in (sanitize_component(c)
                              for c in plan.get('components') or []) if c]
    if not components:
        return None
    return {'response_type': sanitize_text(plan.get('response_type'), 60),
            'intent': sanitize_text(plan.get('intent'), 60),
            'budget_known': plan.get('budget_known') is True,
            'components': components}

# ---------------------------------------------------------------------------
# Pydantic schemas for the Generative UI components.
# ---------------------------------------------------------------------------
try:
    from pydantic import BaseModel as _BM, ConfigDict as _CD, Field as _F

    class _Strict(_BM):
        model_config = _CD(extra='forbid')

    class ChartPoint(_Strict):
        label: str = _F(min_length=1, max_length=120)
        value: float
        product_id: str | None = None
        date: str | None = None

    class ChartSeries(_Strict):
        label: str = _F(min_length=1, max_length=120)
        points: list[ChartPoint] = _F(min_length=1, max_length=24)

    class ChartComponent(_Strict):
        type: str = 'chart'
        chart_kind: str
        title: str = _F(min_length=1, max_length=160)
        unit: str | None = None
        series: list[ChartSeries] = _F(min_length=1, max_length=6)
        source: str | None = None
        freshness: str | None = None
        note: str | None = None
        review_gate: dict | None = None

    class TableColumn(_Strict):
        key: str = _F(min_length=1, max_length=60)
        label: str = _F(min_length=1, max_length=80)
        sortable: bool = True

    class DataTableComponent(_Strict):
        type: str = 'data_table'
        title: str | None = None
        columns: list[TableColumn] = _F(min_length=1, max_length=12)
        rows: list[dict] = _F(min_length=1, max_length=50)
        sortable: bool = True
        filterable: bool = True
        sticky_first_column: bool = True
        highlight_differences: bool = True

    class GalleryImage(_Strict):
        url: str
        alt: str = ''

    class ImageGalleryComponent(_Strict):
        type: str = 'image_gallery'
        product_id: str
        images: list[GalleryImage] = _F(min_length=1, max_length=12)
        title: str | None = None

    class VariantGroup(_Strict):
        name: str = _F(min_length=1, max_length=60)
        options: list[str] = _F(min_length=2, max_length=24)

    class VariantSelectorComponent(_Strict):
        type: str = 'variant_selector'
        product_id: str
        groups: list[VariantGroup] = _F(min_length=1, max_length=6)
        title: str | None = None

    class FormField(_Strict):
        name: str = _F(min_length=1, max_length=60)
        label: str = _F(min_length=1, max_length=80)
        kind: str
        options: list[str] = _F(default_factory=list, max_length=40)
        min: float | None = None
        max: float | None = None
        value: str | float | None = None

    class FilterFormComponent(_Strict):
        type: str = 'filter_form'
        fields: list[FormField] = _F(min_length=1, max_length=8)
        title: str | None = None
        submit_label: str | None = None

    class ProsConsComponent(_Strict):
        type: str = 'pros_cons'
        product_id: str | None = None
        pros: list[str] = _F(default_factory=list, max_length=4)
        cons: list[str] = _F(default_factory=list, max_length=4)
        title: str | None = None

    class SourceRow(_Strict):
        label: str = _F(min_length=1, max_length=120)
        freshness: str
        url: str | None = None
        note: str | None = None

    class SourceFreshnessComponent(_Strict):
        type: str = 'source_freshness'
        sources: list[SourceRow] = _F(min_length=1, max_length=8)
        title: str | None = None

    class ShareComponent(_Strict):
        type: str = 'share_conversation'
        actions: list[str] = _F(min_length=1, max_length=4)
        share_url: str | None = None
        title: str | None = None

    class ProductListComponent(_Strict):
        type: str
        product_ids: list[str] = _F(min_length=1, max_length=20)
        title: str | None = None

    COMPONENT_SCHEMAS = {
        'chart': ChartComponent, 'data_table': DataTableComponent,
        'image_gallery': ImageGalleryComponent,
        'variant_selector': VariantSelectorComponent,
        'filter_form': FilterFormComponent, 'pros_cons': ProsConsComponent,
        'source_freshness': SourceFreshnessComponent,
        'share_conversation': ShareComponent,
        'product_carousel': ProductListComponent,
        'product_grid': ProductListComponent,
    }
except Exception:  # pragma: no cover
    COMPONENT_SCHEMAS = {}

def component_schema():
    """Machine-readable registry + JSON schemas (for docs/clients)."""
    return {'version': 1,
            'components': {name: {**reg, 'intents': list(reg['intents']),
                                  'props': list(reg['props']),
                                  'schema': (COMPONENT_SCHEMAS[name]
                                             .model_json_schema()
                                             if name in COMPONENT_SCHEMAS
                                             else None)}
                           for name, reg in COMPONENT_REGISTRY.items()},
            'intent_components': {k: list(v)
                                  for k, v in INTENT_COMPONENTS.items()}}

# ---------------------------------------------------------------------------
# Real-data builders. Each returns None instead of inventing data.
# ---------------------------------------------------------------------------
def _title(product):
    from backend.product_title import display_name
    return sanitize_text(display_name(product), 80) or 'Product'

def bar_chart_from_products(products, metric='price', title=None, unit='₹'):
    points = []
    for p in _valid_products(products):
        value = _num(p.get(metric))
        if value is None or value < 0:
            continue
        points.append({'label': _title(p), 'value': value,
                       'product_id': str(p['id'])})
    if len(points) < 2:
        return None
    label = {'price': 'Saved price', 'rating': 'Saved rating'}.get(
        metric, metric.replace('_', ' ').title())
    return {'type': 'chart', 'chart_kind': 'bar',
            'title': title or f'{label} compared', 'unit': unit,
            'series': [{'label': label, 'points': points[:8]}],
            'source': 'My saved product list', 'freshness': 'historical',
            'note': 'Old saved prices, not today\'s prices.'
                    if metric == 'price' else 'Saved values only.'}

_RADAR_AXES = (('ram_gb', 'RAM'), ('storage_gb', 'Storage'),
               ('battery_mah', 'Battery'), ('screen_inches', 'Screen'),
               ('rear_camera_mp', 'Camera'), ('refresh_rate_hz', 'Refresh'))

def _spec_number(product, key):
    attrs = product.get('attributes') or {}
    entry = attrs.get(key)
    if isinstance(entry, dict):
        return _num(entry.get('number'))
    specs = product.get('specs') or {}
    match = re.search(r'[\d,]+(?:\.\d+)?', str(specs.get(key) or ''))
    return _num(match.group(0).replace(',', '')) if match else None

def radar_chart_from_products(products):
    """Relative spec radar. Needs >=2 products sharing >=3 numeric axes;
    values are scaled 0-100 against the best in this set and labelled so."""
    items = _valid_products(products)[:4]
    if len(items) < 2:
        return None
    axes = []
    for key, label in _RADAR_AXES:
        values = [_spec_number(p, key) for p in items]
        if all(v is not None and v > 0 for v in values):
            axes.append((label, values))
    if len(axes) < 3:
        return None
    series = [{'label': _title(p),
               'points': [{'label': label,
                           'value': round(100 * values[i] / max(values), 1),
                           'product_id': str(p['id'])}
                          for label, values in axes]}
              for i, p in enumerate(items)]
    return {'type': 'chart', 'chart_kind': 'radar',
            'title': 'Details compared (relative)', 'unit': '% of best here',
            'series': series, 'source': 'My saved product list',
            'freshness': 'historical',
            'note': '100 means best in this set. It is not a test score.'}

def spec_chart_from_product(product):
    """One product's numeric specs as bars; >=3 real values required."""
    if not isinstance(product, dict) or product.get('id') is None:
        return None
    points = []
    for key, label in _RADAR_AXES:
        value = _spec_number(product, key)
        if value is not None and value > 0:
            points.append({'label': label, 'value': value,
                           'product_id': str(product['id'])})
    if len(points) < 3:
        return None
    return {'type': 'chart', 'chart_kind': 'spec',
            'title': f"{_title(product)} details", 'unit': None,
            'series': [{'label': _title(product), 'points': points}],
            'source': 'My saved product list', 'freshness': 'historical',
            'note': 'Saved details only. Units differ per bar.'}

def line_chart_from_history(history, title='Price history'):
    """Line chart ONLY from dated history points. No history, no chart."""
    points = []
    for row in history or []:
        if not isinstance(row, dict):
            continue
        date = str(row.get('date') or row.get('observed_at') or '')[:10]
        value = _num(row.get('price', row.get('value')))
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) and value is not None:
            points.append({'label': date, 'date': date, 'value': value})
    points.sort(key=lambda p: p['date'])
    if len(points) < 2 or len({p['date'] for p in points}) < 2:
        return None
    return {'type': 'chart', 'chart_kind': 'line', 'title': title,
            'unit': '₹', 'series': [{'label': 'Price', 'points': points}],
            'source': 'Saved price history', 'freshness': 'historical',
            'note': 'Past saved prices. Today\'s price may differ.'}

def sentiment_chart_from_reviews(review_insights):
    """Sentiment ONLY when the review-evidence gate allows a summary."""
    if not isinstance(review_insights, dict):
        return None
    gate = review_insights.get('evidence_gate') or {}
    if gate.get('summary_allowed') is not True:
        return None
    intelligence = review_insights.get('intelligence') or {}
    counts = intelligence.get('credibility_counts') or {}
    points = [{'label': sanitize_text(k, 60), 'value': _num(v)}
              for k, v in counts.items() if _num(v) is not None]
    if len(points) < 2 or sum(p['value'] for p in points) <= 0:
        return None
    return {'type': 'chart', 'chart_kind': 'sentiment',
            'title': 'What reviews look like', 'unit': 'reviews',
            'series': [{'label': 'Reviews', 'points': points}],
            'source': 'Reviews I can use', 'freshness': 'historical',
            'note': 'Rough guide only. This cannot prove reviews are real.',
            'review_gate': {'summary_allowed': True,
                            'analyzed_reviews': gate.get('analyzed_reviews'),
                            'source_count': gate.get('source_count')}}

def data_table_from_comparison(comparison):
    if not isinstance(comparison, dict):
        return None
    products = _valid_products(comparison.get('products'))
    rows_in = comparison.get('rows') or []
    if len(products) < 2 or not rows_in:
        return None
    columns = [{'key': 'detail', 'label': 'Detail', 'sortable': True}] + [
        {'key': f'p{i}', 'label': _title(p), 'sortable': True}
        for i, p in enumerate(products)]
    rows = []
    for row in rows_in[:30]:
        if not isinstance(row, dict) or not row.get('label'):
            continue
        cells = {'detail': sanitize_text(row['label'], 80)}
        for i, value in enumerate(row.get('values') or []):
            cells[f'p{i}'] = sanitize_text(value, 120)
        rows.append({'cells': cells})
    if not rows:
        return None
    return {'type': 'data_table', 'title': 'Compare side by side',
            'columns': columns, 'rows': rows, 'sortable': True,
            'filterable': True, 'sticky_first_column': True,
            'highlight_differences': True}

def gallery_from_product(product):
    if not isinstance(product, dict) or product.get('id') is None:
        return None
    urls = []
    for raw in [product.get('image')] + list(product.get('images') or []):
        url = sanitize_url(raw.get('url') if isinstance(raw, dict) else raw)
        if url and url not in urls:
            urls.append(url)
    if not urls:
        return None
    return {'type': 'image_gallery', 'product_id': str(product['id']),
            'title': _title(product),
            'images': [{'url': u, 'alt': _title(product)} for u in urls[:8]]}

def variants_from_product(product):
    if not isinstance(product, dict) or product.get('id') is None:
        return None
    groups = []
    colours = [sanitize_text(c, 40) for c in
               product.get('variant_colours') or [] if str(c).strip()]
    if len(colours) >= 2:
        groups.append({'name': 'Colour', 'options': colours[:12]})
    sizes = [sanitize_text(s, 40) for s in
             product.get('variant_sizes') or [] if str(s).strip()]
    if len(sizes) >= 2:
        groups.append({'name': 'Size', 'options': sizes[:12]})
    if not groups:
        return None
    return {'type': 'variant_selector', 'product_id': str(product['id']),
            'title': 'Choose a variant', 'groups': groups}

def pros_cons_from_product(product):
    if not isinstance(product, dict):
        return None
    from backend.plain_language import readable_specs
    pros = readable_specs(product.get('specs'), 3)
    if product.get('rating') is not None:
        pros.append(f"Saved rating {product['rating']}/5")
    cons = []
    if product.get('review_count') is None:
        cons.append('Review count is missing')
    if product.get('rating') is None:
        cons.append('No rating is saved')
    cons.append('Today\'s price and stock are not confirmed')
    if not pros and not cons:
        return None
    return {'type': 'pros_cons',
            'product_id': str(product['id']) if product.get('id') else None,
            'title': _title(product), 'pros': pros[:4], 'cons': cons[:4]}

def source_freshness_component(sources=None, products=None):
    rows = []
    for src in sources or []:
        if isinstance(src, dict) and src.get('label'):
            freshness = src.get('freshness')
            rows.append({'label': sanitize_text(src['label'], 120),
                         'freshness': freshness if freshness in
                         FRESHNESS_KINDS else 'unknown',
                         'url': sanitize_url(src.get('url')),
                         'note': sanitize_text(src.get('note'), 160) or None})
    if not rows and products:
        rows.append({'label': 'My saved product list',
                     'freshness': 'historical', 'url': None,
                     'note': 'Old saved prices. Check today\'s price '
                             'before you buy.'})
    if not rows:
        return None
    return {'type': 'source_freshness', 'title': 'Where this came from',
            'sources': rows[:8]}

def share_component(share=None):
    share = share if isinstance(share, dict) else {}
    actions = [a for a in share.get('actions') or
               ['copy_text', 'download_text'] if a in SHARE_ACTIONS]
    url = sanitize_url(share.get('share_url'))
    if 'copy_link' in actions and not url:
        actions.remove('copy_link')  # never invent a share link
    if not actions:
        return None
    return {'type': 'share_conversation', 'actions': actions,
            'share_url': url, 'title': 'Share this chat'}

def filter_form_component(state=None, refinements=None):
    state = state if isinstance(state, dict) else {}
    fields = []
    if state.get('category'):
        fields.append({'name': 'category', 'label': 'Product type',
                       'kind': 'select', 'options': list(CATEGORIES),
                       'value': state['category']})
    fields.append({'name': 'budget_max', 'label': 'Maximum budget (₹)',
                   'kind': 'range', 'min': 0, 'max': 200000,
                   'value': state.get('budget_max')})
    brands = []
    if isinstance(refinements, dict):
        brands = [str(b.get('value') if isinstance(b, dict) else b)
                  for b in refinements.get('brands') or []][:20]
    if brands:
        fields.append({'name': 'brand', 'label': 'Brand', 'kind': 'select',
                       'options': brands, 'value': None})
    fields.append({'name': 'priority', 'label': 'Most important',
                   'kind': 'radio',
                   'options': ['Camera', 'Battery', 'Performance',
                               'Display', 'Lowest price'],
                   'value': None})
    return {'type': 'filter_form', 'title': 'Refine your search',
            'submit_label': 'Show products', 'fields': fields[:8]}

# ---------------------------------------------------------------------------
# Plain-text fallback for every component (copy/share/no-JS/screen reader).
# ---------------------------------------------------------------------------
def component_plain_text(component, products=None):
    if not isinstance(component, dict):
        return ''
    ctype = component.get('type')
    by_id = {str(p['id']): p for p in _valid_products(products)}
    if ctype in ('text', 'markdown', 'empty_state', 'error_state'):
        return sanitize_text(component.get('content')
                             or component.get('message'), 4000) or (
            'No products found. Change one choice and try again.'
            if ctype == 'empty_state' else '')
    if ctype in ('product_cards', 'product_carousel', 'product_grid'):
        lines = []
        for i, pid in enumerate(component.get('product_ids') or [], 1):
            p = by_id.get(str(pid))
            if p:
                price = _num(p.get('price'))
                lines.append(f"{i}. {_title(p)}"
                             + (f" — ₹{price:,.0f}" if price else ''))
        return '\n'.join(lines)
    if ctype == 'chart':
        lines = [sanitize_text(component.get('title'), 160)]
        for series in component.get('series') or []:
            for point in series.get('points') or []:
                lines.append(f"- {series.get('label')}: "
                             f"{point.get('label')} = {point.get('value')}"
                             f"{component.get('unit') or ''}")
        if component.get('note'):
            lines.append(sanitize_text(component['note'], 300))
        return '\n'.join(x for x in lines if x)
    if ctype in ('data_table', 'comparison_table', 'spec_table'):
        lines = [sanitize_text(component.get('title'), 160)]
        if ctype == 'spec_table' and not component.get('rows'):
            from backend.plain_language import readable_specs
            for pid in component.get('product_ids') or []:
                product = by_id.get(str(pid))
                if product:
                    lines += readable_specs(product.get('specs'), 8)
        if ctype == 'comparison_table' and not component.get('rows'):
            for pid in component.get('product_ids') or []:
                product = by_id.get(str(pid))
                if product:
                    lines.append(_title(product))
        for row in component.get('rows') or []:
            if isinstance(row, dict) and isinstance(row.get('cells'), dict):
                lines.append(' | '.join(str(v) for v in
                                        row['cells'].values()))
            elif isinstance(row, dict) and row.get('label'):
                values = row.get('values') or [row.get('value')]
                lines.append(f"{row['label']}: "
                             + ' | '.join(str(v) for v in values))
        return '\n'.join(x for x in lines if x)
    if ctype == 'pros_cons':
        lines = []
        if component.get('pros'):
            lines.append('Good points: ' + '; '.join(component['pros']))
        if component.get('cons'):
            lines.append('Watch out: ' + '; '.join(component['cons']))
        return '\n'.join(lines)
    if ctype == 'source_freshness':
        return '\n'.join(
            f"Source: {s.get('label')} ({s.get('freshness')})"
            + (f" — {s['note']}" if s.get('note') else '')
            for s in component.get('sources') or [])
    if ctype == 'clarification':
        return sanitize_text(component.get('question'), 300)
    if ctype in ('quick_replies', 'category_selector', 'filter_chips'):
        options = component.get('replies') or component.get('options') \
            or component.get('chips') or []
        return 'Options: ' + ', '.join(str(o) for o in options)
    if ctype == 'filter_form':
        return '\n'.join(f"{f.get('label')}: "
                         + ', '.join(f.get('options') or [])
                         for f in component.get('fields') or [])
    if ctype == 'variant_selector':
        return '\n'.join(f"{g.get('name')}: " + ', '.join(g.get('options') or [])
                         for g in component.get('groups') or [])
    if ctype == 'image_gallery':
        return '\n'.join(img.get('alt') or 'Product photo'
                         for img in component.get('images') or [])
    if ctype == 'review_summary':
        data = component.get('data') or {}
        return sanitize_text(component.get('text')
                             or data.get('message'), 1000) \
            or 'Reviews: not enough reviews to summarise.'
    if ctype == 'purchase_links':
        return '\n'.join(str(l.get('url')) for l in
                         component.get('links') or [] if l.get('url'))
    if ctype == 'budget_slider':
        return 'What is your budget?'
    if ctype == 'share_conversation':
        return sanitize_text(component.get('share_url'), 300)
    return ''

def plain_text_fallback(plan, message_text='', products=None):
    """Whole-answer plain text. Never empty when there is an answer."""
    parts = []
    if message_text:
        parts.append(sanitize_text(message_text, 4000))
    for component in (plan or {}).get('components') or []:
        if component.get('type') in ('text', 'markdown') and message_text:
            continue
        text = component_plain_text(component, products)
        if text and text not in parts:
            parts.append(text)
    return '\n\n'.join(parts)
