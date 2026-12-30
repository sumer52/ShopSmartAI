"""Validated UI plans. Only structured, validated inputs control the UI:
unvalidated model text can never add product cards, sliders or tables.
"""
from backend.intent import INTENTS, CATEGORIES

COMPONENT_TYPES = ('text', 'markdown', 'product_cards', 'budget_slider',
 'category_selector', 'filter_chips', 'quick_replies', 'comparison_table',
 'spec_table', 'review_summary', 'clarification', 'empty_state',
 'error_state', 'purchase_links')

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
                  budget_known=False):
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
        components.append({'type': 'product_cards',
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
    return not errors, errors
