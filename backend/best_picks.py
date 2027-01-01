"""Smart Filter + Instant Result: focused best picks, review and price
intelligence (V5).

Accuracy rules enforced here:
- Mandatory constraints first: strict budget, excluded brands, category,
  excluded/mismatched condition. A product that cannot be verified against
  a strict budget (unknown price) is excluded, with the reason counted.
- Pros are factual statements about *recorded* attributes only. Missing
  evidence is reported as unknown, never as a con about the product and
  never filled in. Catalog ratings are not used as review evidence.
- With no authorized reviews, ``review_evidence`` is exactly
  'Insufficient review evidence.'
- Historical prices are labelled historical; a purchase link is exposed
  only for a verified retailer URL.
- Review analysis reports *indicators* only, never a definitive verdict
  on any review. Price history is never invented: no history function
  exists because no authorized price observations exist yet.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher

from backend.offers import (Offer, group_offers_by_identity,
                            identity_from_product, normalize_condition,
                            offer_from_product)
from backend.retailers import WorkflowStage, workflow_status  # noqa: F401  (re-export)
from backend.product_title import annotate_product as _annotate_title

INSUFFICIENT_REVIEW_EVIDENCE = 'Insufficient review evidence.'

_PRIORITY_LEXICON = (
    ('camera', r'\b(?:camera|photography|photos?|selfie)\b'),
    ('battery', r'\b(?:battery|battery backup|long lasting battery)\b'),
    ('charging', r'\b(?:fast charging|charging speed|quick charge)\b'),
    ('display', r'\b(?:display|screen|amoled|oled|brightness)\b'),
    ('performance', r'\b(?:performance|processor|speed|fast|gaming|games?)\b'),
    ('ram', r'\b(?:ram|multitasking)\b'),
    ('storage', r'\b(?:storage|internal memory)\b'),
    ('sound', r'\b(?:sound|audio|speakers?|bass)\b'),
    ('lightweight', r'\b(?:lightweight|light weight|portable|slim|thin)\b'),
    ('build', r'\b(?:build quality|durability|durable|sturdy)\b'),
    ('value', r'\b(?:value for money|budget friendly|cheap|cheapest|affordable)\b'),
    ('5g', r'\b5g\b'),
)
# Verified numeric attribute behind each priority (None = textual evidence).
_PRIORITY_ATTR = {'camera': 'rear_camera_mp', 'battery': 'battery_mah',
                  'display': 'screen_inches', 'ram': 'ram_gb',
                  'storage': 'storage_gb'}
_ATTR_LABELS = {'ram_gb': ('RAM', 'GB'), 'storage_gb': ('storage', 'GB'),
                'battery_mah': ('battery', 'mAh'),
                'rear_camera_mp': ('rear camera', 'MP'),
                'screen_inches': ('display', 'inch'),
                'refresh_rate_hz': ('refresh rate', 'Hz'),
                'weight_kg': ('weight', 'kg'),
                'capacity_l': ('capacity', 'L'),
                'screen_size_inches': ('display', 'inch')}


# --------------------------------------------------------------------------
# Constraint extraction (deterministic; complements backend.intent)
# --------------------------------------------------------------------------
def extract_constraints(message, state=None):
    """Structured constraints from a shopping message.

    Uses ``backend.intent.classify`` for category/brands/budget, then adds
    what classify does not model: priorities and condition. It also fixes
    one classify trap deterministically: a priority noun must not steal
    the category from an explicit device noun ('phone with good camera'
    is Smartphones, not Cameras)."""
    from backend.intent import classify
    text = str(message or '')
    lowered = text.casefold()
    result = classify(text, state)
    category = result.get('category')
    if re.search(r'\b(?:smartphones?|mobile phones?|phones?|mobiles?|'
                 r'iphones?|android phones?)\b', lowered) \
            and category in ('Cameras', 'Other Electronics', None):
        category = 'Smartphones'
    elif re.search(r'\b(?:laptops?|macbooks?|chromebooks?)\b', lowered) \
            and category in ('Cameras', 'Other Electronics', None):
        category = 'Laptops'

    from backend.intent import extract_priorities
    priorities = extract_priorities(text)

    excluded_conditions, condition, condition_strict = [], None, False
    for cond, words in (('refurbished', r'refurbished|renewed|reconditioned'),
                        ('used', r'used|pre-?owned|second[ -]hand'),
                        ('open_box', r'open[ -]box')):
        if re.search(r'\b(?:not|no|never|avoid|without|exclude|excluding|'
                     r"don't want|do not want)\s+(?:a\s+|an\s+)?(?:"
                     + words + r')\b', lowered):
            excluded_conditions.append(cond)
    # Excluding refurbished/used does NOT verify 'new': condition stays
    # None (unknown) unless the user explicitly requires new-only.
    if re.search(r'\b(?:brand new|new only|only new|sealed pack)\b', lowered):
        condition, condition_strict = 'new', True
        for cond in ('refurbished', 'used', 'open_box'):
            if cond not in excluded_conditions:
                excluded_conditions.append(cond)
    elif re.search(r'\b(?:refurbished|renewed)\s+(?:is\s+)?(?:ok|okay|fine|'
                   r'acceptable)\b', lowered):
        excluded_conditions = [c for c in excluded_conditions
                               if c != 'refurbished']
        condition = None

    required = {}
    m = re.search(r'\b(\d{1,3})\s*gb\s*(?:ram|lpddr|ddr[345])\b', lowered)
    if m:
        required['ram_gb'] = int(m.group(1))
    m = re.search(r'\b(\d{2,4})\s*gb\s*(?:storage|rom|ssd|internal)\b', lowered)
    if m:
        required['storage_gb'] = int(m.group(1))
    m = re.search(r'\b(\d{4,5})\s*mah\b', lowered)
    if m:
        required['battery_mah'] = int(m.group(1))

    budget = result.get('budget') or {}
    return {'query': text, 'category': category,
            'preferred_brands': list(result.get('preferred_brands') or []),
            'excluded_brands': list(result.get('excluded_brands') or []),
            'budget_min': budget.get('min'), 'budget_max': budget.get('max'),
            'budget_strict': bool(budget.get('strict', True)),
            'priorities': priorities, 'condition': condition,
            'excluded_conditions': excluded_conditions,
            'condition_strict': condition_strict,
            'condition_label': ('New only (verified condition required)'
                                if condition_strict else
                                'Excluding ' + '/'.join(excluded_conditions)
                                + '; condition otherwise unknown, not verified new'
                                if excluded_conditions else
                                'Condition unknown — not verified new'),
            'required': required,
            'intents': result.get('intents'), 'primary': result.get('primary'),
            'language': result.get('language')}


# --------------------------------------------------------------------------
# Price intelligence (no fictitious history)
# --------------------------------------------------------------------------
def _as_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(
                str(value).strip().replace('Z', '+00:00'))
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def is_stale(observed_at, max_age_days=7, now=None):
    """True/False from an observation time; None when unknown."""
    observed = _as_datetime(observed_at)
    if observed is None:
        return None
    now = _as_datetime(now) or datetime.now(timezone.utc)
    return (now - observed).total_seconds() > max_age_days * 86400


def price_freshness(source=None, observed_at=None, freshness=None,
                    max_age_days=7, now=None):
    """'historical' | 'observed' | 'stale' | 'unknown'."""
    if freshness == 'historical' or source == 'historical_catalog':
        return 'historical'
    stale = is_stale(observed_at, max_age_days=max_age_days, now=now)
    if stale is None:
        return freshness if freshness in ('observed', 'stale') else 'unknown'
    return 'stale' if stale else 'observed'


def total_cost(price, delivery_cost=None):
    """Total only when delivery is known; unknown delivery is not free."""
    if price is None:
        return {'price': None, 'delivery_cost': delivery_cost, 'total': None,
                'delivery_known': delivery_cost is not None,
                'label': 'Price unknown; total cannot be calculated.'}
    if delivery_cost is None:
        return {'price': price, 'delivery_cost': None, 'total': None,
                'delivery_known': False,
                'label': 'Delivery cost unknown; total not calculated.'}
    return {'price': price, 'delivery_cost': delivery_cost,
            'total': price + delivery_cost, 'delivery_known': True,
            'label': 'Price plus known delivery cost.'}


def price_per_unit(price, quantity, unit=None):
    """Unit price for a recorded quantity, or None when not computable."""
    try:
        price, quantity = float(price), float(quantity)
    except (TypeError, ValueError):
        return None
    if price <= 0 or quantity <= 0:
        return None
    return {'price_per_unit': price / quantity, 'quantity': quantity,
            'unit': unit}


def discount_verified(mrp, price, *, mrp_verified=False):
    """Sanity-check a claimed discount. Arithmetic sanity is not source
    verification: ``verified`` is True only when the MRP itself comes from
    a verified source (``mrp_verified``) and the numbers are sane."""
    try:
        mrp, price = float(mrp), float(price)
    except (TypeError, ValueError):
        return {'verified': False, 'sanity_ok': False, 'discount_pct': None,
                'reason': 'MRP or price is missing. Discount cannot be checked.'}
    if mrp <= 0 or price <= 0 or price > mrp:
        return {'verified': False, 'sanity_ok': False, 'discount_pct': None,
                'reason': 'Price is higher than MRP. This discount looks wrong.'}
    pct = round((mrp - price) / mrp * 100, 2)
    if pct > 90:
        return {'verified': False, 'sanity_ok': False, 'discount_pct': pct,
                'reason': 'Discount above 90% looks wrong. Please check it.'}
    if not mrp_verified:
        return {'verified': False, 'sanity_ok': True, 'discount_pct': pct,
                'reason': 'The maths is right, but MRP is not confirmed. '
                          'So the discount is not confirmed.'}
    return {'verified': True, 'sanity_ok': True, 'discount_pct': pct,
            'reason': 'Discount checks out against a confirmed MRP.'}


# --------------------------------------------------------------------------
# Review intelligence: indicators only, never a definitive verdict
# --------------------------------------------------------------------------
_POS = re.compile(r'\b(?:good|great|excellent|smooth|fast|bright|durable|'
                  r'reliable|impressive|love|works well|comfortable)\b', re.I)
_NEG = re.compile(r'\b(?:bad|poor|slow|lag|lags|laggy|drains?|defective|'
                  r'broken|broke|overheats?|disappointed|terrible|worst|'
                  r'does not work|not good)\b', re.I)
_INCENTIVE = re.compile(r'\b(?:free product|incentivi[sz]ed|paid review|'
                        r'received\b.{0,40}\bfor (?:a |my )?review|'
                        r'sponsored|in exchange for (?:a |my )?review)\b', re.I)


def _review_fields(review):
    if isinstance(review, str):
        return {'text': review}
    review = review or {}
    return {'text': str(review.get('text') or review.get('body') or ''),
            'rating': review.get('rating'),
            'verified_purchase': review.get('verified_purchase'),
            'created_at': review.get('created_at') or review.get('reviewed_at')
            or review.get('date'),
            'incentivized': review.get('incentivized')}


def analyze_reviews(reviews):
    """Suspicious-pattern *indicators* in a review set.

    Returns indicators (duplicate text, repetitive language, rating
    patterns, incentivized disclosure, sudden activity, rating-text
    inconsistency, verified-purchase coverage). An indicator is a reason
    to look closer, never proof about any individual review. Empty or
    tiny sets return insufficient evidence."""
    rows = [_review_fields(r) for r in (reviews or [])]
    rows = [r for r in rows if r['text'].strip() or r['rating'] is not None]
    n = len(rows)
    verified = sum(1 for r in rows if r.get('verified_purchase') is True)
    verified_known = sum(1 for r in rows
                         if r.get('verified_purchase') is not None)
    base = {'review_count': n,
            'verified_purchase': {'verified': verified,
                                  'known': verified_known, 'total': n},
            'disclaimer': 'Indicators only; not a determination of '
                          'inauthenticity for any review.'}
    if n == 0:
        return {**base, 'status': 'insufficient_evidence', 'indicators': [],
                'summary': INSUFFICIENT_REVIEW_EVIDENCE}

    indicators = []

    def add(kind, indexes, detail):
        if indexes:
            indicators.append({'type': kind, 'count': len(indexes),
                               'review_indexes': sorted(indexes),
                               'detail': detail,
                               'severity': 'indicator_only'})

    normalized = [' '.join(re.findall(r'\w+', r['text'].casefold()))
                  for r in rows]
    counts = Counter(t for t in normalized if len(t.split()) >= 5)
    add('duplicate_text',
        [i for i, t in enumerate(normalized)
         if len(t.split()) >= 5 and counts[t] > 1],
        'Identical review text appears more than once.')
    repetitive = set()
    for i in range(n):
        for j in range(i + 1, n):
            a, b = normalized[i], normalized[j]
            if len(a) < 30 or a == b:
                continue
            if 0.8 <= len(b) / len(a) <= 1.25 and SequenceMatcher(
                    None, a[:800], b[:800]).ratio() >= 0.92:
                repetitive.update((i, j))
    add('repetitive_language', repetitive,
        'Near-identical wording across reviews.')
    add('incentivized_disclosure',
        [i for i, r in enumerate(rows)
         if r.get('incentivized') is True or _INCENTIVE.search(r['text'])],
        'Review discloses an incentive, free product or sponsorship.')
    add('rating_text_inconsistency',
        [i for i, r in enumerate(rows)
         if r.get('rating') is not None and (
             (r['rating'] <= 2 and _POS.search(r['text'])
              and not _NEG.search(r['text']))
             or (r['rating'] >= 4 and _NEG.search(r['text'])
                 and not _POS.search(r['text'])))],
        'Star rating and review text point in opposite directions.')
    ratings = [r['rating'] for r in rows if r.get('rating') is not None]
    if len(ratings) >= 5:
        extreme = [i for i, r in enumerate(rows)
                   if r.get('rating') in (1, 5)]
        if len(set(ratings)) == 1:
            add('rating_pattern', list(range(n)),
                f'All {len(ratings)} ratings are identical '
                f'({ratings[0]} stars).')
        elif len(extreme) / len(ratings) >= 0.9:
            add('rating_pattern', extreme,
                'Ratings are almost entirely 1-star or 5-star extremes.')
    dates = Counter(str(r['created_at'])[:10] for r in rows
                    if r.get('created_at'))
    dated = sum(dates.values())
    if dated >= 10:
        burst = {d for d, c in dates.items() if c >= 5 and c / dated >= 0.6}
        add('sudden_activity',
            [i for i, r in enumerate(rows)
             if str(r.get('created_at'))[:10] in burst],
            'Most dated reviews arrived on a single day; this can also '
            'follow a launch or promotion.')
    if verified_known and verified == 0:
        add('no_verified_purchases', list(range(n)),
            'No review is marked as a verified purchase; evidence is '
            'weaker, which alone says nothing about authenticity.')

    if n < 3:
        status = 'insufficient_evidence'
        summary = INSUFFICIENT_REVIEW_EVIDENCE
    elif indicators:
        status = 'indicators_found'
        summary = (f'{len(indicators)} indicator type(s) found across {n} '
                   'reviews; treat ratings with caution.')
    else:
        status = 'no_indicators_found'
        summary = f'No suspicious-pattern indicators found across {n} reviews.'
    return {**base, 'status': status, 'indicators': indicators,
            'summary': summary}


# --------------------------------------------------------------------------
# Best-pick selection
# --------------------------------------------------------------------------
def _numeric_attr(product, key):
    for source in (product.get('attributes') or {}, product.get('specs') or {},
                   product.get('original_specifications') or {}):
        if not isinstance(source, dict) or source.get(key) in (None, ''):
            continue
        value = source[key]
        if isinstance(value, dict):
            value = value.get('number', value.get('value'))
        if isinstance(value, (int, float)):
            return float(value)
        m = re.search(r'\d+(?:\.\d+)?', str(value).replace(',', ''))
        if m:
            return float(m.group(0))
    identity = identity_from_product(product)
    if key in ('ram_gb', 'storage_gb'):
        value = getattr(identity, key)
        return float(value) if value is not None else None
    return None


def _candidate(item):
    """Normalise a catalog dict or Offer into one candidate record."""
    if isinstance(item, Offer):
        product = {'id': item.external_id, 'name': item.title,
                   'brand': item.identity.brand, 'model': item.identity.model,
                   'gtin': item.identity.gtin,
                   'colour': item.identity.colour, 'size': item.identity.size,
                   'price': item.price,
                   'currency': item.currency, 'product_url': item.url,
                   'url_verified': item.url_verified,
                   'condition': item.identity.condition,
                   'specs': dict(item.identity.specs),
                   'source': item.source, 'retailer': item.retailer,
                   'freshness': item.freshness,
                   'observed_at': item.observed_at,
                   'delivery_cost': item.delivery_cost}
        if item.identity.ram_gb is not None:
            product['specs']['ram_gb'] = item.identity.ram_gb
        if item.identity.storage_gb is not None:
            product['specs']['storage_gb'] = item.identity.storage_gb
        return _annotate_title(product)
    return dict(item or {})


def _verified_attributes(product, priorities):
    attrs = {}
    keys = {'ram_gb', 'storage_gb', 'battery_mah', 'rear_camera_mp',
            'screen_inches', 'refresh_rate_hz', 'weight_kg', 'capacity_l'}
    keys.update(_PRIORITY_ATTR[p] for p in priorities if p in _PRIORITY_ATTR)
    for key in sorted(keys):
        value = _numeric_attr(product, key)
        if value is not None:
            attrs[key] = int(value) if float(value).is_integer() else value
    return attrs


def _review_evidence(product):
    reviews = product.get('reviews') or []
    authorized = bool(product.get('reviews_authorized')
                      or product.get('review_source_authorized'))
    if not reviews or not authorized:
        return INSUFFICIENT_REVIEW_EVIDENCE
    analysis = analyze_reviews(reviews)
    if analysis['status'] == 'insufficient_evidence':
        return INSUFFICIENT_REVIEW_EVIDENCE
    return analysis['summary']


def select_best(products, constraints=None, *, max_more=2, now=None):
    """1-2 focused picks: best overall + best value, plus a few more.

    ``products`` are catalog dicts and/or :class:`~backend.offers.Offer`
    objects; ``constraints`` is an :func:`extract_constraints` dict (or a
    raw message string). Mandatory constraints filter first; scoring uses
    recorded attributes only. Zero eligible products returns no picks and
    an explanation naming the binding constraints -- never a substitute
    that violates them."""
    if isinstance(constraints, str):
        constraints = extract_constraints(constraints)
    constraints = constraints or {}
    category = constraints.get('category')
    budget_max = constraints.get('budget_max')
    budget_min = constraints.get('budget_min')
    budget_strict = constraints.get('budget_strict', True)
    preferred = [str(b).casefold()
                 for b in constraints.get('preferred_brands') or []]
    excluded_brands = {str(b).casefold()
                       for b in constraints.get('excluded_brands') or []}
    priorities = list(constraints.get('priorities') or [])
    condition = normalize_condition(constraints.get('condition'))
    excluded_conditions = {normalize_condition(c) for c in
                           constraints.get('excluded_conditions') or []}
    excluded_conditions.discard(None)
    condition_strict = bool(constraints.get('condition_strict'))
    required = constraints.get('required') or {}
    accessory_kind = constraints.get('accessory_kind')
    if not accessory_kind and constraints.get('q'):
        try:
            from backend.identity import parse_accessory_query
            parsed = parse_accessory_query(constraints['q'])
            accessory_kind = parsed['kind'] if parsed else None
        except Exception:
            accessory_kind = None

    candidates = [_candidate(p) for p in (products or [])]
    # One slot per product identity; keep every offer for the pick.
    offers_by_candidate = defaultdict(list)
    if candidates:
        probe = []
        for index, product in enumerate(candidates):
            try:
                offer = offer_from_product(
                    product,
                    source=product.get('source') or 'historical_catalog',
                    retailer=product.get('retailer'),
                    freshness=product.get('freshness') or 'historical')
            except (ValueError, TypeError):
                offer = Offer(identity=identity_from_product(product),
                              source=product.get('source')
                              or 'historical_catalog', freshness='historical')
            offer.external_id = str(index)
            probe.append(offer)
        representatives = []
        for group in group_offers_by_identity(probe):
            members = [int(o.external_id) for o in group['offers']]
            priced = [i for i in members
                      if candidates[i].get('price') is not None]
            rep = min(priced, key=lambda i: candidates[i]['price']) \
                if priced else members[0]
            representatives.append(rep)
            offers_by_candidate[id(candidates[rep])] = [candidates[i] for i in members]
        candidates = [candidates[i] for i in sorted(representatives)]
        # Colour/finish variants are one pick slot (live A35 Navy/Iceblue
        # duplicate). Collapsed rows stay visible as variant_options and
        # their offers merge into the kept candidate.
        from backend.identity import dedupe_variants
        collapsed = dedupe_variants(candidates)
        if len(collapsed) < len(candidates):
            by_id = {id(c): c for c in candidates}
            kept_ids = set()
            for kept in collapsed:
                # dedupe_variants returns shallow copies; match back by
                # identity fields to merge the original offers.
                match = next((c for c in candidates
                              if c.get('id') == kept.get('id')
                              and c.get('name') == kept.get('name')), kept)
                kept_ids.add(id(match))
                offers = list(offers_by_candidate.get(id(match), [match]))
                for option in kept.get('variant_options') or []:
                    for c in candidates:
                        if c.get('id') == option.get('id') and \
                                c.get('name') == option.get('name'):
                            offers.extend(
                                offers_by_candidate.get(id(c), [c]))
                match['variant_options'] = kept.get('variant_options')
                match['variant_colours'] = kept.get('variant_colours')
                match['variant_count'] = kept.get('variant_count')
                offers_by_candidate[id(match)] = offers
            candidates = [c for c in candidates if id(c) in kept_ids]

    excluded_reasons = Counter()
    eligible = []
    for product in candidates:
        identity = identity_from_product(product)
        brand_key = (identity.brand or '').casefold()
        price = product.get('price')
        reason = None
        if category and product.get('category') \
                and product['category'] != category:
            reason = 'category_mismatch'
        elif brand_key and brand_key in excluded_brands:
            reason = 'excluded_brand'
        elif budget_max is not None and price is None:
            reason = 'price_unknown_cannot_verify_budget'
        elif budget_max is not None and price is not None and (
                price > budget_max if budget_strict
                else price > budget_max * 1.1):
            reason = 'over_budget'
        elif budget_min is not None and price is not None \
                and price < budget_min:
            reason = 'below_budget_min'
        elif identity.condition in excluded_conditions:
            reason = 'excluded_condition'
        elif condition and identity.condition \
                and identity.condition != condition:
            reason = 'condition_mismatch'
        elif condition and condition_strict and not identity.condition:
            reason = 'condition_unknown_cannot_verify'
        if reason is None and category and price is not None:
            try:
                from backend.identity import implausible_price
                if implausible_price(category, price,
                                     product.get('currency') or 'INR'):
                    reason = 'implausible_price_for_category'
            except Exception:
                pass
        if reason is None:
            for key, minimum in required.items():
                value = _numeric_attr(product, key)
                if value is not None and value < minimum:
                    reason = f'below_required_{key}'
                    break
        if reason:
            excluded_reasons[reason] += 1
        else:
            eligible.append(product)

    if accessory_kind and eligible:
        # Exact sub-type only while exact rows were supplied: a
        # tempered-glass protector is never Best Overall/Value for a
        # case query. With no exact row the near accessories remain
        # eligible and pick() labels the mismatch honestly.
        from backend.identity import filter_exact_accessory
        eligible = filter_exact_accessory(eligible, accessory_kind)

    applied = {'category': category, 'budget_max': budget_max,
               'budget_strict': budget_strict,
               'preferred_brands': constraints.get('preferred_brands') or [],
               'excluded_brands': sorted(excluded_brands),
               'priorities': priorities, 'condition': condition,
               'excluded_conditions': sorted(excluded_conditions),
               'accessory_kind': accessory_kind,
               'condition_label': constraints.get('condition_label') or (
                   'New only (verified condition required)' if condition_strict
                   else 'Excluding ' + '/'.join(sorted(excluded_conditions))
                   + '; condition otherwise unknown, not verified new'
                   if excluded_conditions else
                   'Condition unknown — not verified new')}
    if not eligible:
        binding = ', '.join(f'{r} ({c})' for r, c in
                            excluded_reasons.most_common()) or 'no products supplied'
        return {'best_overall': None, 'best_value': None, 'more': [],
                'eligible_count': 0, 'excluded_reasons': dict(excluded_reasons),
                'constraints': applied,
                'explanation': 'No product fits all your choices. '
                               + ('Main reason: ' + ', '.join(
                                   {'over_budget': 'over budget',
                                    'wrong_category': 'wrong product type',
                                    'excluded_brand': 'brand you excluded',
                                    'wrong_brand': 'wrong brand',
                                    'condition': 'condition you excluded',
                                    'accessory_mismatch': 'wrong accessory type',
                                    }.get(r, r.replace('_', ' '))
                                   for r, _c in
                                   excluded_reasons.most_common(2)) + '. '
                                  if excluded_reasons else '')
                               + 'Change one choice, like budget or brand. '
                               'I will not show a product that breaks them.'}

    # Score on recorded attributes only; missing = less evidence, not a
    # fabricated poor value.
    attr_ranges = {}
    for key in {v for v in _PRIORITY_ATTR.values()} | {
            'ram_gb', 'storage_gb', 'battery_mah', 'rear_camera_mp'}:
        values = [v for v in (_numeric_attr(p, key) for p in eligible)
                  if v is not None]
        if values:
            attr_ranges[key] = (min(values), max(values))

    def attr_score(product):
        # Priority attributes weigh double; general verified attributes
        # still count, so a phone is not judged on camera alone.
        weights = {key: 1.0 for key in
                   ('ram_gb', 'storage_gb', 'battery_mah', 'rear_camera_mp')}
        for priority in priorities:
            key = _PRIORITY_ATTR.get(priority)
            if key:
                weights[key] = 2.0
        weighted, total_weight, known = 0.0, 0.0, 0
        for key, weight in weights.items():
            value = _numeric_attr(product, key)
            if value is None or key not in attr_ranges:
                continue
            known += 1
            low, high = attr_ranges[key]
            score = 0.5 if high == low else \
                0.25 + 0.75 * (value - low) / (high - low)
            weighted += weight * score
            total_weight += weight
        coverage = known / len(weights) if weights else 0
        return (weighted / total_weight if total_weight else 0.0), coverage

    def budget_fit(product):
        price = product.get('price')
        if budget_max is None or price is None:
            return 0.5
        try:
            from backend.identity import budget_band_score
            return budget_band_score(price, budget_max)
        except Exception:
            return 0.5

    scored = []
    for product in eligible:
        identity = identity_from_product(product)
        attrs, coverage = attr_score(product)
        brand_bonus = 0.15 if preferred and \
            (identity.brand or '').casefold() in preferred else 0.0
        freshness = price_freshness(product.get('source') or 'historical_catalog',
                                    product.get('observed_at'),
                                    product.get('freshness'), now=now)
        freshness_bonus = 0.05 if freshness == 'observed' else 0.0
        overall = (0.55 * attrs + 0.20 * coverage
                   + 0.15 * budget_fit(product) + brand_bonus
                   + freshness_bonus)
        price = product.get('price')
        # Value: verified-attribute strength per rupee. Attribute-less
        # cheap records score near zero instead of winning on price alone.
        value = ((attrs * (0.4 + 0.6 * coverage)) / price * 10000
                 if price else 0.0) + 0.1 * budget_fit(product) + brand_bonus / 5
        scored.append({'product': product, 'identity': identity,
                       'overall_score': round(overall, 4),
                       'value_score': round(value, 4),
                       'attr_score': round(attrs, 4),
                       'evidence_coverage': round(coverage, 4),
                       'freshness': freshness})

    def pick(entry, role):
        product, identity = entry['product'], entry['identity']
        attrs = _verified_attributes(product, priorities)
        pros, unknowns = [], []
        for key, value in attrs.items():
            label, unit = _ATTR_LABELS.get(key, (key, ''))
            pros.append(f'Recorded {label}: {value:g} {unit}'.strip())
        if budget_max is not None and product.get('price') is not None \
                and product['price'] <= budget_max:
            pros.append(f"Within the ₹{budget_max:,.0f} budget "
                        f"({'strict' if budget_strict else 'approximate'}).")
        if preferred and (identity.brand or '').casefold() in preferred:
            pros.append(f"Matches preferred brand {identity.brand}.")
        elif preferred:
            unknowns.append('Does not match preferred brand(s): '
                            + ', '.join(constraints.get('preferred_brands')
                                        or []) + '.')
        for priority in priorities:
            key = _PRIORITY_ATTR.get(priority)
            if key and key not in attrs:
                unknowns.append(f'{priority} specification unknown '
                                '(not recorded).')
        for key in required:
            if _numeric_attr(product, key) is None:
                unknowns.append(f'Required {key} unknown (not recorded); '
                                'kept because only recorded values below '
                                'the requirement are excluded.')
        if accessory_kind:
            from backend.identity import accessory_mismatch_label
            mismatch = accessory_mismatch_label(
                product.get('name') or product.get('title'),
                accessory_kind)
            if mismatch:
                unknowns.append(mismatch + '.')
        if not identity.condition:
            unknowns.append('Condition unknown — not verified new '
                            '(excluding refurbished listings does not '
                            'verify a new condition).')
        freshness = entry['freshness']
        if freshness == 'historical':
            unknowns.append('Historical dataset price; current price, '
                            'stock and delivery are not verified.')
        elif freshness == 'stale':
            unknowns.append('Price observation is stale; re-check before '
                            'buying.')
        review_evidence = _review_evidence(product)
        if review_evidence == INSUFFICIENT_REVIEW_EVIDENCE:
            unknowns.append(INSUFFICIENT_REVIEW_EVIDENCE)
        url = product.get('product_url') or product.get('url')
        verified_url = url if (url and product.get('url_verified')
                               and str(url).startswith('https://')) else None
        return {'role': role, 'id': product.get('id'),
                'name': product.get('name') or product.get('title'),
                'display_title': product.get('display_title'),
                'raw_title': product.get('raw_title') or product.get('name') or product.get('title'),
                'title_specs': product.get('title_specs') or [],
                'model_code': product.get('model_code'),
                'brand': identity.brand,
                'category': product.get('category') or category,
                'price': product.get('price'),
                'currency': product.get('currency') or 'INR',
                'price_freshness': freshness,
                'price_label': ('Old saved (historical) price'
                                if freshness == 'historical' else
                                'Seen price' if freshness == 'observed'
                                else 'Old seen price'
                                if freshness == 'stale'
                                else 'Price date not known'),
                'retailer': product.get('retailer'),
                'source': product.get('source') or 'historical_catalog',
                'purchase_url': verified_url,
                'url_status': 'verified' if verified_url else
                'no verified purchase link',
                'condition': identity.condition or 'unknown',
                'condition_label': (
                    {'new': 'New (recorded)',
                     'refurbished': 'Refurbished (recorded)',
                     'used': 'Used (recorded)',
                     'open_box': 'Open box (recorded)'}.get(
                         identity.condition,
                         'Condition unknown — not verified new')),
                'variant_options': product.get('variant_options') or [],
                'variant_colours': product.get('variant_colours') or [],
                'variant_count': product.get('variant_count') or 1,
                'verified_attributes': attrs,
                'pros': pros, 'unknowns': unknowns,
                'review_evidence': review_evidence,
                'scores': {'overall': entry['overall_score'],
                           'value': entry['value_score'],
                           'verified_attributes': entry['attr_score'],
                           'evidence_coverage': entry['evidence_coverage']},
                'offers': [{'retailer': o.get('retailer'),
                            'source': o.get('source') or 'historical_catalog',
                            'price': o.get('price'),
                            'currency': o.get('currency') or 'INR',
                            'freshness': price_freshness(
                                o.get('source'), o.get('observed_at'),
                                o.get('freshness'), now=now)}
                           for o in offers_by_candidate.get(
                               id(product), [product])]}

    def subtype_rank(entry):
        if not accessory_kind:
            return 0
        from backend.identity import accessory_subtype_rank
        return accessory_subtype_rank(
            entry['product'].get('name') or '', accessory_kind)

    # Exact accessory sub-type first: for a case query a lens/screen
    # protector can never be best overall/value, however cheap.
    by_overall = sorted(scored, key=lambda e: (subtype_rank(e),
                                               -e['overall_score'],
                                               e['product'].get('price')
                                               or float('inf')))
    best_overall_entry = by_overall[0]
    remaining = [e for e in by_overall if e is not best_overall_entry]
    priced_remaining = [e for e in remaining
                        if e['product'].get('price') is not None]
    best_value_entry = max(
        priced_remaining,
        key=lambda e: (-subtype_rank(e), e['value_score'])) \
        if priced_remaining else None
    chosen = {id(best_overall_entry)}
    if best_value_entry is not None:
        chosen.add(id(best_value_entry))
    # Diversity in 'more': prefer brands not already shown.
    shown_brands = {(e['identity'].brand or '').casefold()
                    for e in (best_overall_entry, best_value_entry) if e}
    more_entries = []
    for entry in sorted((e for e in by_overall if id(e) not in chosen),
                        key=lambda e: (subtype_rank(e),
                                       (e['identity'].brand or '').casefold()
                                       in shown_brands,
                                       -e['overall_score'])):
        if len(more_entries) >= max_more:
            break
        more_entries.append(entry)
        shown_brands.add((entry['identity'].brand or '').casefold())

    historical_only = all(e['freshness'] == 'historical' for e in scored)
    explanation = (
        f"{len(eligible)} products fit your choices. "
        'Best overall fits your needs most. Best value gives more for '
        'the money. '
        + ('Prices are old saved (historical) prices, not today\'s '
           'shop prices. ' if historical_only else '')
        + 'Reviews are too few to judge here.')
    return {'best_overall': pick(best_overall_entry, 'best_overall'),
            'best_value': pick(best_value_entry, 'best_value')
            if best_value_entry else None,
            'more': [pick(e, 'more') for e in more_entries],
            'eligible_count': len(eligible),
            'excluded_reasons': dict(excluded_reasons),
            'constraints': applied, 'explanation': explanation}
