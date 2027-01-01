"""Universal product identity, separate from retailer offers (V5).

A *product identity* is what the thing is (brand, model, GTIN, variant
discriminators). An *offer* is one source's claim about that identity at a
price at a time. The two are never conflated: the historical catalog can
describe an identity, but it is not a retailer offer, and no offer is
invented here.

Merging rule (accuracy over recall): two identities are
``variants_compatible`` -- safe to merge -- only on a strong shared key
(equal valid GTIN, or equal known brand+model) with no conflicting variant
discriminator (RAM, storage, colour, size, condition). A discriminator that
is known on one side and unknown on the other is *ambiguous* and is not
merged, unless an equal GTIN already pins the variant. Missing GTIN/brand/
model stays unknown (``None``); it is never guessed. This deliberately
misses some true merges rather than risk one incorrect merge.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

try:  # pure helpers, no DB; fall back to local normalisation if unavailable
    from backend.identity import normalize_brand as _normalize_brand
except Exception:  # pragma: no cover
    def _normalize_brand(raw):
        return str(raw).strip() or None if raw else None

CONDITIONS = ('new', 'refurbished', 'used', 'open_box')
FRESHNESS = ('historical', 'observed', 'stale', 'unknown')
# Variant-defining fields: a known-vs-unknown mismatch is ambiguous.
DISCRIMINATORS = ('ram_gb', 'storage_gb', 'colour', 'size', 'condition')

_COLOUR_ALIASES = {'gray': 'grey', 'colour': None, 'color': None}
_CONDITION_ALIASES = {
    'new': 'new', 'brand new': 'new', 'sealed': 'new',
    'refurbished': 'refurbished', 'renewed': 'refurbished',
    'certified refurbished': 'refurbished', 'reconditioned': 'refurbished',
    'used': 'used', 'pre-owned': 'used', 'preowned': 'used',
    'second hand': 'used', 'second-hand': 'used',
    'open box': 'open_box', 'open-box': 'open_box', 'open_box': 'open_box',
}
_COLOURS = ('black', 'white', 'blue', 'green', 'red', 'pink', 'purple',
            'grey', 'gray', 'silver', 'gold', 'yellow', 'orange', 'brown',
            'beige', 'teal', 'violet', 'maroon', 'navy', 'cream', 'ivory',
            'midnight', 'starlight', 'graphite', 'lavender', 'mint',
            'peach', 'rose')


def _norm_text(value):
    if value is None:
        return None
    text = re.sub(r'[^a-z0-9]+', ' ', str(value).casefold()).strip()
    return ' '.join(text.split()) or None


def normalize_condition(value):
    """Canonical condition, or None when unknown/unrecognised."""
    if not value:
        return None
    key = ' '.join(str(value).casefold().replace('_', ' ').split())
    return _CONDITION_ALIASES.get(key)


def normalize_colour(value):
    text = _norm_text(value)
    if not text:
        return None
    return _COLOUR_ALIASES.get(text, text)


def normalize_size(value):
    """'UK 9' / '9 UK' / 9.0 -> '9'; 'XL' -> 'xl'; unknown -> None."""
    if value is None or value == '':
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(int(value)) if float(value).is_integer() else str(value)
    text = _norm_text(value)
    if not text:
        return None
    text = re.sub(r'\b(?:uk|us|eu|size)\b', ' ', text)
    text = ' '.join(text.split())
    m = re.fullmatch(r'(\d+)(?: 0+)?', text)
    return m.group(1) if m else text or None


def valid_gtin(value):
    """GTIN-8/12/13/14 with a correct check digit, else None (unknown).

    An invalid or malformed barcode is not a strong key and must not be
    used to merge products."""
    if value is None:
        return None
    digits = re.sub(r'[\s-]', '', str(value).strip())
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14):
        return None
    total = 0
    for i, ch in enumerate(digits[:-1]):
        # Weight alternates 3/1 counting from the digit left of the check.
        total += int(ch) * (3 if (len(digits) - i) % 2 == 0 else 1)
    if (10 - total % 10) % 10 != int(digits[-1]):
        return None
    return digits


def _number(value):
    """Numeric value from a number, '8 GB', or {number/value, unit} dict."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, dict):
        value = value.get('number', value.get('value'))
        if value is None:
            return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    m = re.search(r'\d+(?:\.\d+)?', str(value).replace(',', ''))
    return float(m.group(0)) if m else None


def _gb(value):
    """RAM/storage in GB; '1 TB' -> 1024. Unknown -> None."""
    if value is None:
        return None
    number = _number(value)
    if number is None:
        return None
    text = str(value.get('value', '') if isinstance(value, dict) else value)
    if re.search(r'\btb\b', text, re.I):
        number *= 1024
    return int(number) if float(number).is_integer() else number


def _spec_value(product, *keys):
    for source in (product.get('attributes') or {}, product.get('specs') or {},
                   product.get('original_specifications') or {}):
        if not isinstance(source, dict):
            continue
        for key in keys:
            if source.get(key) not in (None, ''):
                return source[key]
    return None


def _title_variant(name):
    """RAM/storage/colour/condition explicitly stated in a title."""
    text = str(name or '').casefold()
    ram = storage = None
    m = re.search(r'(\d+(?:\.\d+)?)\s*gb\s*(?:ram|lpddr|ddr[345])', text)
    if m:
        ram = _gb(m.group(1))
    m = re.search(r'(\d+(?:\.\d+)?)\s*(gb|tb)\s*(?:storage|rom|ssd|hdd|internal)', text)
    if m:
        storage = _gb(m.group(1) + ' ' + m.group(2))
    if ram is None or storage is None:
        # '8GB/128GB' / '8 GB + 128 GB' phone shorthand, in that order.
        m = re.search(r'\b(\d{1,2})\s*gb\s*[/+]\s*(\d{2,4})\s*gb\b', text)
        if m:
            ram = ram if ram is not None else _gb(m.group(1))
            storage = storage if storage is not None else _gb(m.group(2))
    colour = next((c for c in _COLOURS
                   if re.search(r'\b' + c + r'\b', text)), None)
    condition = None
    if re.search(r'\b(?:refurbished|renewed|reconditioned)\b', text) \
            and not re.search(r'\bnot\s+(?:refurbished|renewed)\b', text):
        condition = 'refurbished'
    elif re.search(r'\b(?:pre-?owned|second[ -]hand|used)\b', text):
        condition = 'used'
    elif re.search(r'\bopen[ -]box\b', text):
        condition = 'open_box'
    return ram, storage, colour, condition


@dataclass(frozen=True)
class NormalizedIdentity:
    """What the product is. Every field may be None = unknown."""
    brand: str | None = None
    model: str | None = None
    gtin: str | None = None
    specs: dict = field(default_factory=dict)
    colour: str | None = None
    size: str | None = None
    ram_gb: float | None = None
    storage_gb: float | None = None
    condition: str | None = None

    def __post_init__(self):
        object.__setattr__(self, 'brand',
                           _normalize_brand(self.brand) if self.brand else None)
        object.__setattr__(self, 'model', _norm_text(self.model))
        object.__setattr__(self, 'gtin', valid_gtin(self.gtin))
        object.__setattr__(self, 'colour', normalize_colour(self.colour))
        object.__setattr__(self, 'size', normalize_size(self.size))
        object.__setattr__(self, 'condition',
                           normalize_condition(self.condition))
        object.__setattr__(self, 'ram_gb', _gb(self.ram_gb))
        object.__setattr__(self, 'storage_gb', _gb(self.storage_gb))
        specs = {}
        for key, value in (self.specs or {}).items():
            if value in (None, ''):
                continue
            number = _number(value)
            specs[str(key)] = number if number is not None \
                else _norm_text(value)
        object.__setattr__(self, 'specs',
                           {k: v for k, v in specs.items() if v is not None})

    @property
    def brand_key(self):
        return _norm_text(self.brand)

    def to_dict(self):
        return {'brand': self.brand, 'model': self.model, 'gtin': self.gtin,
                'specs': dict(self.specs), 'colour': self.colour,
                'size': self.size, 'ram_gb': self.ram_gb,
                'storage_gb': self.storage_gb, 'condition': self.condition}


def identity_from_product(product):
    """NormalizedIdentity from a catalog product / offer-shaped dict.

    Only recorded fields are used. When no model field exists, the title
    minus brand and variant tokens stands in as the model phrase; variant
    tokens are removed there precisely so that RAM/colour differences are
    judged by the discriminator fields, not by title wording."""
    if isinstance(product, NormalizedIdentity):
        return product
    if isinstance(product, Offer):
        return product.identity
    product = product or {}
    name = product.get('name') or product.get('title') or ''
    brand = product.get('brand')
    ram = _gb(_spec_value(product, 'ram_gb', 'ram'))
    storage = _gb(_spec_value(product, 'storage_gb', 'storage', 'rom_gb'))
    colour = product.get('colour') or product.get('color') \
        or _spec_value(product, 'colour', 'color')
    size = product.get('size') or _spec_value(product, 'size')
    condition = normalize_condition(product.get('condition'))
    t_ram, t_storage, t_colour, t_condition = _title_variant(name)
    ram = ram if ram is not None else t_ram
    storage = storage if storage is not None else t_storage
    colour = colour or t_colour
    condition = condition or t_condition
    model = product.get('model')
    if not model and name:
        model = _norm_text(name)
        if brand and model:
            model = re.sub(r'^' + re.escape(_norm_text(brand) or '') + r'\b',
                           ' ', model)
        model = re.sub(r'\b\d+(?:\.\d+)?\s*(?:gb|tb)\b', ' ', model or '')
        model = re.sub(r'\b(?:ram|rom|storage|ssd|hdd|refurbished|renewed|'
                       r'pre owned|second hand|used|open box|brand new|new)\b',
                       ' ', model)
        model = re.sub(r'\b(?:' + '|'.join(_COLOURS) + r')\b', ' ', model)
        model = ' '.join(model.split()) or None
    gtin = None
    for key in ('gtin', 'ean', 'upc', 'barcode'):
        gtin = valid_gtin(product.get(key))
        if gtin:
            break
    specs = {}
    for source in (product.get('specs') or {}, product.get('attributes') or {}):
        if isinstance(source, dict):
            specs.update({k: v for k, v in source.items()
                          if k not in ('ram_gb', 'storage_gb', 'colour',
                                       'color', 'size')})
    return NormalizedIdentity(brand=brand, model=model, gtin=gtin,
                              specs=specs, colour=colour, size=size,
                              ram_gb=ram, storage_gb=storage,
                              condition=condition)


def identity_key(identity):
    """Deterministic strong key, or None when identity is too weak.

    GTIN keys include known discriminators, so two records sharing a GTIN
    but stating different RAM never share a key. Brand+model keys likewise
    include known discriminators. A key is an index, not a merge decision:
    use :func:`variants_compatible` / :func:`group_offers_by_identity`."""
    identity = identity_from_product(identity) \
        if not isinstance(identity, NormalizedIdentity) else identity
    if identity.gtin:
        base = 'gtin:' + identity.gtin
    elif identity.brand_key and identity.model:
        base = f'brand-model:{identity.brand_key}|{identity.model}'
    else:
        return None
    parts = [base]
    for name in DISCRIMINATORS:
        value = getattr(identity, name)
        if value is not None:
            parts.append(f'{name}={value}')
    return '|'.join(parts)


def _discriminator_conflict(a, b):
    for name in DISCRIMINATORS:
        va, vb = getattr(a, name), getattr(b, name)
        if va is not None and vb is not None and va != vb:
            return name
    return None


def variants_compatible(a, b):
    """True only when merging a and b cannot merge different variants.

    - Conflicting RAM/storage/colour/size/condition: never compatible.
    - Equal valid GTIN (and no discriminator conflict): compatible; the
      GTIN already identifies the variant, so an unknown colour on one
      side is not ambiguity. Different GTINs: never compatible.
    - Otherwise equal known brand+model is required, and every
      discriminator known on either side must be known and equal on both
      (known-vs-unknown is ambiguous, hence not merged).
    - Conflicting recorded specs (same key, both known, different):
      not compatible. A spec recorded on one side only is descriptive,
      not variant-defining, and does not block a merge."""
    a = identity_from_product(a)
    b = identity_from_product(b)
    if _discriminator_conflict(a, b):
        return False
    for key in set(a.specs) & set(b.specs):
        if a.specs[key] != b.specs[key]:
            return False
    if a.gtin and b.gtin:
        return a.gtin == b.gtin
    if a.gtin or b.gtin:
        # One side pinned by GTIN, the other not: only merge when the
        # unpinned side fully specifies the same variant.
        if not (a.brand_key and a.brand_key == b.brand_key
                and a.model and a.model == b.model):
            return False
    elif not (a.brand_key and a.brand_key == b.brand_key
              and a.model and a.model == b.model):
        return False
    return all(getattr(a, name) == getattr(b, name)
               for name in DISCRIMINATORS)


def _parse_observed(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError:
            return None
    # A naive timestamp's timezone is unknown; treating it as UTC can shift
    # staleness by hours, never by the days the stale threshold uses.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@dataclass
class Offer:
    """One source's price claim about one identity. Never fabricated:
    price/url/observed_at are None when the source did not provide them."""
    identity: NormalizedIdentity
    retailer: str | None = None          # None for non-retailer sources
    price: float | None = None
    currency: str = 'INR'
    url: str | None = None
    url_verified: bool = False           # verified as a live retailer link
    freshness: str = 'unknown'           # historical|observed|stale|unknown
    observed_at: datetime | str | None = None
    delivery_cost: float | None = None   # None = unknown, not free
    source: str = 'unknown'              # e.g. historical_catalog
    title: str | None = None
    external_id: str | None = None

    def __post_init__(self):
        self.identity = identity_from_product(self.identity)
        for name in ('price', 'delivery_cost'):
            value = getattr(self, name)
            if value is not None:
                value = _number(value)
                if value is None or value < 0 or (name == 'price' and value == 0):
                    raise ValueError(f'invalid offer {name}: {value!r}')
                setattr(self, name, value)
        currency = str(self.currency or 'INR').upper()
        if not re.fullmatch(r'[A-Z]{3}', currency):
            raise ValueError(f'invalid currency: {self.currency!r}')
        self.currency = currency
        if self.url is not None and not re.match(r'^https?://', str(self.url)):
            raise ValueError('offer url must be http(s)')
        if self.freshness not in FRESHNESS:
            raise ValueError(f'invalid freshness: {self.freshness!r}')
        self.observed_at = _parse_observed(self.observed_at)

    @property
    def identity_key(self):
        return identity_key(self.identity)

    @property
    def total_cost(self):
        """Price + delivery, only when delivery is actually known.
        Unknown delivery yields None, never an assumed free delivery."""
        if self.price is None or self.delivery_cost is None:
            return None
        return self.price + self.delivery_cost

    @property
    def known_cost(self):
        """Best comparable cost: total when known, else the bare price."""
        return self.total_cost if self.total_cost is not None else self.price

    def to_dict(self):
        return {'identity_key': self.identity_key,
                'identity': self.identity.to_dict(),
                'retailer': self.retailer, 'price': self.price,
                'currency': self.currency, 'url': self.url,
                'url_verified': self.url_verified,
                'freshness': self.freshness,
                'observed_at': self.observed_at.isoformat()
                if self.observed_at else None,
                'delivery_cost': self.delivery_cost,
                'total_cost': self.total_cost, 'source': self.source,
                'title': self.title, 'external_id': self.external_id}


def offer_from_product(product, *, source='historical_catalog',
                       retailer=None, freshness='historical'):
    """Wrap a recorded catalog product as a labelled historical offer.

    The recorded price is a historical dataset price. The recorded URL, if
    any, is carried as recorded data with ``url_verified=False``; it is not
    presented as a verified purchase link."""
    product = product or {}
    price = _number(product.get('price', product.get('selling_price')))
    if price is not None and price <= 0:
        price = None
    url = product.get('product_url') or product.get('url')
    if url and not re.match(r'^https?://', str(url)):
        url = None
    return Offer(identity=identity_from_product(product), retailer=retailer,
                 price=price, currency=product.get('currency') or 'INR',
                 url=url, url_verified=bool(product.get('url_verified')),
                 freshness=freshness,
                 observed_at=product.get('observed_at')
                 or product.get('snapshot'),
                 delivery_cost=_number(product.get('delivery_cost')),
                 source=source,
                 title=product.get('name') or product.get('title'),
                 external_id=str(product['id']) if product.get('id') else None)


def dedupe_offers(offers):
    """Drop exact duplicate offers, keeping the freshest observation.

    Exact duplicate = same retailer/source, same URL (or same identity key
    when no URL), same price and currency. The same product at two
    retailers, or at two prices, is kept: that difference is the signal."""
    best = {}
    order = []
    for offer in offers or []:
        key = (offer.retailer, offer.source,
               offer.url or offer.identity_key, offer.price, offer.currency)
        if key not in best:
            best[key] = offer
            order.append(key)
        else:
            current = best[key]
            if (offer.observed_at or datetime.min.replace(tzinfo=timezone.utc)) \
                    > (current.observed_at
                       or datetime.min.replace(tzinfo=timezone.utc)):
                best[key] = offer
    return [best[key] for key in order]


def _merged_identity(offers):
    """Representative identity: known fields unioned (members are pairwise
    compatible, so known fields cannot conflict)."""
    merged = {}
    specs = {}
    for offer in offers:
        ident = offer.identity
        for name in ('brand', 'model', 'gtin', 'colour', 'size', 'ram_gb',
                     'storage_gb', 'condition'):
            if merged.get(name) is None and getattr(ident, name) is not None:
                merged[name] = getattr(ident, name)
        specs.update(ident.specs)
    return NormalizedIdentity(specs=specs, **merged)


def group_offers_by_identity(offers):
    """Cluster offers by product identity without incorrect merges.

    Most-specified identities cluster first, so an ambiguous offer (e.g.
    colour unknown) that could match two variant groups matches neither
    and stays a singleton group flagged ``ambiguous``. An offer joins a
    group only if it is compatible with every member."""
    offers = dedupe_offers(list(offers or []))

    def specificity(offer):
        ident = offer.identity
        return -sum(getattr(ident, name) is not None
                    for name in DISCRIMINATORS + ('gtin', 'brand', 'model'))

    def loose_match(a, b):
        # No conflict and a shared strong key, but a discriminator is
        # unknown on one side: possibly the same variant, not provably.
        if _discriminator_conflict(a, b):
            return False
        if a.gtin and b.gtin:
            return a.gtin == b.gtin
        return bool(a.brand_key and a.brand_key == b.brand_key
                    and a.model and a.model == b.model)

    groups = []
    for offer in sorted(offers, key=specificity):
        candidates = [g for g in groups
                      if all(variants_compatible(offer.identity, member.identity)
                             for member in g)]
        if len(candidates) == 1:
            candidates[0].append(offer)
        else:
            loose = [g for g in groups
                     if all(loose_match(offer.identity, member.identity)
                            for member in g)]
            group = _AmbiguousGroup([offer]) if len(loose) > 1 else [offer]
            groups.append(group)
    result = []
    for group in groups:
        identity = _merged_identity(group)
        priced = [o for o in group if o.known_cost is not None]
        result.append({
            'identity_key': identity_key(identity),
            'identity': identity,
            'offers': list(group),
            'retailers': sorted({o.retailer for o in group if o.retailer}),
            'sources': sorted({o.source for o in group}),
            'best_offer': min(priced, key=lambda o: o.known_cost)
            if priced else None,
            'ambiguous': isinstance(group, _AmbiguousGroup),
        })
    return result


class _AmbiguousGroup(list):
    """Marker: this singleton could have matched >1 variant group."""
