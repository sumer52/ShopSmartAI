"""Conversation state: partial updates only, never repeat a question.

State is a plain JSON-safe dict. apply_turn() returns a NEW state; fields
the user did not mention are preserved. A category switch keeps budget,
language and excluded brands, and drops category-specific attributes
(e.g. ram_gb does not follow the user from laptops to clothing).
"""
import copy, re

STATE_KEYS = ('intent', 'category', 'subcategory', 'budget_min', 'budget_max',
 'preferred_brands', 'excluded_brands', 'mandatory', 'optional', 'usage',
 'displayed_products', 'selected_product', 'comparison_products', 'language',
 'unanswered_questions', 'history', 'asked_questions')

# Attributes that only make sense for some categories.
_ATTR_CATEGORIES = {
 'ram_gb': {'Laptops', 'Smartphones', 'Tablets'},
 'storage_gb': {'Laptops', 'Smartphones', 'Tablets', 'Computer Accessories'},
 'processor': {'Laptops', 'Smartphones', 'Tablets'},
 'screen_inches': {'Laptops', 'Smartphones', 'Tablets', 'Televisions'},
 'battery_mah': {'Smartphones', 'Tablets', 'Headphones', 'Smartwatches'},
 'network': {'Smartphones', 'Tablets'},
 'resolution': {'Televisions', 'Laptops', 'Cameras'},
 'size': {'Clothing', 'Footwear', 'Fashion Accessories'},
 'material': {'Clothing', 'Footwear', 'Fashion Accessories', 'Furniture'},
 'gender': {'Clothing', 'Footwear', 'Fashion Accessories', 'Watches'},
}
_USAGE = ('coding', 'programming', 'gaming', 'photography', 'video editing',
 'office', 'study', 'running', 'travel', 'music', 'business')

try:
    from pydantic import BaseModel, ConfigDict, Field
    class ConversationState(BaseModel):
        """Validated state contract; apply_turn still returns a plain dict."""
        model_config = ConfigDict(extra='ignore')
        intent: str | None = None
        category: str | None = None
        subcategory: str | None = None
        budget_min: int | float | None = None
        budget_max: int | float | None = None
        preferred_brands: list[str] = Field(default_factory=list)
        excluded_brands: list[str] = Field(default_factory=list)
        mandatory: dict = Field(default_factory=dict)
        optional: dict = Field(default_factory=dict)
        usage: str | None = None
        displayed_products: list = Field(default_factory=list)
        selected_product: object = None
        comparison_products: list = Field(default_factory=list)
        language: str = 'en'
        unanswered_questions: list[str] = Field(default_factory=list)
        history: list[dict] = Field(default_factory=list)
        asked_questions: list[str] = Field(default_factory=list)
except Exception:  # pragma: no cover
    ConversationState = None

def new_state(overrides=None):
    state = {'intent': None, 'category': None, 'subcategory': None,
     'budget_min': None, 'budget_max': None, 'preferred_brands': [],
     'excluded_brands': [], 'mandatory': {}, 'optional': {}, 'usage': None,
     'displayed_products': [], 'selected_product': None,
     'comparison_products': [], 'language': 'en', 'unanswered_questions': [],
     'history': [], 'asked_questions': []}
    if isinstance(overrides, dict):
        for key, value in overrides.items():
            if key in state:
                state[key] = copy.deepcopy(value)
    return state

def _pid(product):
    return product.get('id') if isinstance(product, dict) else product

def _price(product):
    try:
        return float(product['price']) if isinstance(product, dict) else None
    except (KeyError, TypeError, ValueError):
        return None

def _specs(message):
    t = str(message or '').casefold()
    specs = {}
    for pattern, key in [(r'(\d+)\s*gb\s*ram', 'ram_gb'),
                         (r'ram\s*(\d+)\s*gb', 'ram_gb'),
                         (r'(\d+)\s*gb\s*(?:ssd|storage|rom)', 'storage_gb'),
                         (r'(\d+)\s*mah', 'battery_mah'),
                         (r'(\d+(?:\.\d+)?)\s*(?:inch|inches)', 'screen_inches')]:
        m = re.search(pattern, t)
        if m:
            bound = 'max' if re.search(r'\b(?:under|below|max|up to)\s*' + re.escape(m[1]), t) \
                else 'min' if re.search(r'\b(?:at least|minimum|min)\b', t) else None
            specs[key] = {bound: float(m[1])} if bound else m[1]
    colour = re.search(r'\b(black|white|red|blue|green|pink|grey|gray|silver|gold|beige|brown)\b', t)
    if colour and not re.search(r'\b(?:not|no|without|exclude)\s+' + colour[1], t):
        specs['colour'] = colour[1]
    size = re.search(r'\bsize\s*[: -]?\s*(XXXL|XXL|XL|XS|S|M|L|\d+(?:\.\d+)?)\b',
                     str(message or ''), re.I)
    if size:
        specs['size'] = size[1]
    return specs

def apply_turn(state, classification, message):
    """Fold one classified user turn into state (partial update)."""
    new = new_state(state if isinstance(state, dict) else None)
    cls = classification if isinstance(classification, dict) else {}
    primary = cls.get('primary')
    new['intent'] = primary
    # Language: a short numeric / follow-up turn does not reset the language.
    language = cls.get('language')
    if language and not (language == 'en' and new['language'] != 'en'
                         and len(str(message or '').split()) <= 3):
        new['language'] = language
    category = cls.get('category')
    if category and category != new['category']:
        # Switch: keep budget/language/excluded brands; drop attrs that do
        # not apply to the new category; reset selection/comparison.
        for bucket in ('mandatory', 'optional'):
            new[bucket] = {k: v for k, v in new[bucket].items()
                           if k not in _ATTR_CATEGORIES
                           or category in _ATTR_CATEGORIES[k]}
        new['category'] = category
        new['subcategory'] = cls.get('subcategory')
        new['selected_product'] = None
        new['comparison_products'] = []
        new['displayed_products'] = []
        # A preferred brand from the old category does not carry over
        # (excluded brands do, per contract).
        new['preferred_brands'] = []
    elif cls.get('subcategory'):
        new['subcategory'] = cls['subcategory']
    budget = cls.get('budget')
    if isinstance(budget, dict):
        lo, hi = budget.get('min'), budget.get('max')
        # Reversed / invalid ranges never overwrite the last valid budget.
        if not (lo is not None and hi is not None and lo > hi) \
                and not (hi is not None and hi < 0):
            if lo is not None:
                new['budget_min'] = lo
            if hi is not None:
                new['budget_max'] = hi
    if re.search(r'\b(?:remove|clear|no|any)\s+(?:the\s+)?(?:budget|price limit)\b'
                 r'|\bno budget limit\b', str(message or '').casefold()):
        new['budget_min'] = new['budget_max'] = None
    for brand in cls.get('excluded_brands') or []:
        if brand not in new['excluded_brands']:
            new['excluded_brands'].append(brand)
        new['preferred_brands'] = [b for b in new['preferred_brands']
                                   if b.casefold() != brand.casefold()]
    for brand in cls.get('preferred_brands') or []:
        if brand not in new['preferred_brands'] \
                and brand.casefold() not in {b.casefold() for b in new['excluded_brands']}:
            new['preferred_brands'].append(brand)
    # Cheaper / too-expensive: cap below the reference (selected or first
    # displayed) product, not below the cheapest item already shown.
    refs = cls.get('references') or []
    if any(r.get('kind') == 'cheaper' for r in refs) and new['displayed_products']:
        reference = next((p for p in new['displayed_products']
                          if _pid(p) == new['selected_product']),
                         new['displayed_products'][0])
        price = _price(reference)
        if price is not None:
            cap = round(price - 0.01, 2)
            new['budget_max'] = cap if new['budget_max'] is None \
                else min(new['budget_max'], cap)
    specs = _specs(message)
    mandatory_words = bool(re.search(r'\b(?:must|only|at least|minimum|required)\b',
                                     str(message or '').casefold()))
    for key, value in specs.items():
        if key in _ATTR_CATEGORIES and new['category'] \
                and new['category'] not in _ATTR_CATEGORIES[key]:
            continue
        (new['mandatory'] if mandatory_words else new['optional'])[key] = value
    usage = next((u for u in _USAGE
                  if re.search(r'\b' + re.escape(u) + r'\b',
                               str(message or '').casefold())), None)
    if usage:
        new['usage'] = usage
    resolved = resolve_references(new, cls)
    if primary == 'comparison' and len(resolved) >= 2:
        new['comparison_products'] = resolved[:5]
    elif resolved and primary in ('product_reference', 'purchase_assistance',
                                  'review_analysis'):
        new['selected_product'] = resolved[0]
    if primary == 'correction' and not category:
        new['selected_product'] = None  # "not this": drop the selection
    # Answered fields leave the unanswered list and are never re-asked.
    answered = set()
    if new['category']:
        answered.add('category')
    if new['budget_max'] is not None or new['budget_min'] is not None:
        answered.add('budget')
    if new['preferred_brands'] or new['excluded_brands']:
        answered.add('brand')
    if new['usage']:
        answered.add('usage')
    new['unanswered_questions'] = [q for q in new['unanswered_questions']
                                   if q not in answered]
    for field in answered:
        if field in (state or {}).get('unanswered_questions', []) \
                and field not in new['asked_questions']:
            new['asked_questions'].append(field)
    if ConversationState is not None:
        ConversationState.model_validate(new)  # guardrail: state stays typed
    new['history'] = (new['history'] + [{'intent': primary,
                       'intents': list(cls.get('intents') or []),
                       'category': new['category']}])[-50:]
    return new

def next_clarification(state):
    """One highest-value material question, or None.

    Delegates to backend.chatbot_experience.next_clarification: category,
    then budget, then size (sized categories), use-case, brand — skipping
    every known or already-asked field so a question is never repeated.
    """
    from backend.chatbot_experience import next_clarification as _next
    state = state if isinstance(state, dict) else {}
    mandatory = state.get('mandatory') or {}
    optional = state.get('optional') or {}
    return _next({
        'category': state.get('category'),
        'budget_min': state.get('budget_min'),
        'budget_max': state.get('budget_max'),
        'preferred_brands': state.get('preferred_brands'),
        'excluded_brands': state.get('excluded_brands'),
        'size': mandatory.get('size') or optional.get('size'),
        'use_case': state.get('usage'),
        'asked_questions': state.get('asked_questions') or [],
    })

def resolve_references(state, classification):
    """Product ids referenced by this turn, from displayed_products only."""
    state = state if isinstance(state, dict) else {}
    displayed = state.get('displayed_products') or []
    refs = (classification or {}).get('references') or []
    ids = []
    for ref in refs:
        kind, value = ref.get('kind'), ref.get('value')
        if kind == 'ordinal' and isinstance(value, int) \
                and 1 <= value <= len(displayed):
            ids.append(_pid(displayed[value - 1]))
        elif kind == 'both':
            ids.extend(_pid(p) for p in displayed[:2])
        elif kind == 'brand':
            for product in displayed:
                if isinstance(product, dict) and (
                        str(product.get('brand') or '').casefold() == str(value).casefold()
                        or str(value).casefold() in str(product.get('name') or '').casefold()):
                    ids.append(_pid(product))
                    break
        elif kind == 'previous':
            ids.append(state.get('selected_product')
                       or (_pid(displayed[0]) if displayed else None))
        elif kind == 'cheaper' and displayed:
            reference = next((p for p in displayed
                              if _pid(p) == state.get('selected_product')),
                             displayed[0])
            price = _price(reference)
            if price is not None:
                cheaper = [p for p in displayed
                           if _price(p) is not None and _price(p) < price]
                ids.extend(_pid(p) for p in sorted(cheaper, key=_price))
        # same_budget references the budget, not a product: no ids.
    return list(dict.fromkeys(i for i in ids if i is not None))
