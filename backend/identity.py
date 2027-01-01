"""Product-identity guard: accessories are never devices, implausible device
prices are flagged/demoted, use-case minimum-spec gates, budget-band value,
variant dedupe, brand hygiene and Indian-format INR.

Pure functions over recorded catalog fields only. Nothing here invents a
spec, price or review: unknown evidence stays unknown and is labelled so.
Adapted from the 2026-12-30 audit fix-kit where V4 had no equivalent.
"""
import os
import re
import sys
from functools import lru_cache

# Classifier-cache bound (staging P1, 2026-12-30): these caches are keyed
# by full product title, and pool building now runs the classifiers once
# per pool row, so a 65536-entry cache retains a token frozenset /
# identity tuple / variant string for essentially every title it has
# seen (~5.1KB/row measured on a synthetic 17k-row pool, ~86MB, on top
# of the pool rows themselves). Precomputed row flags (row_identity_flags)
# are what later passes reuse; the lru caches only need to cover
# duplicate titles and within-row sharing, so they are capped small.
# SHOPSMART_IDENTITY_CACHE_MAXSIZE raises/lowers the cap on bigger
# instances (0 disables caching); the token-set cache (a ~2.2KB
# frozenset per title) is capped at a quarter of it, max 4096.
def _identity_cache_maxsize():
    try:
        return max(0, min(65536, int(os.getenv(
            'SHOPSMART_IDENTITY_CACHE_MAXSIZE', '4096'))))
    except (TypeError, ValueError):
        return 4096


_IDENTITY_CACHE_MAXSIZE = _identity_cache_maxsize()
_TOKEN_CACHE_MAXSIZE = max(0, min(4096, _IDENTITY_CACHE_MAXSIZE // 4))

DEVICE_CATEGORIES = {'Smartphones', 'Laptops', 'Tablets', 'Televisions',
                     'Smartwatches', 'Cameras', 'Headphones'}

# A recorded INR price below these floors cannot be the device itself in the
# historical catalog (audit: a ₹99 "Smartphone" topped category search).
# It is flagged and demoted, never deleted or repriced.
IMPLAUSIBLE_FLOOR_INR = {'Smartphones': 1000, 'Laptops': 3000, 'Tablets': 1500,
                         'Televisions': 3000, 'Cameras': 1000,
                         'Smartwatches': 300, 'Headphones': 50}

# Accessory head-phrases. Matched in the lead listing phrase only, so a real
# device that merely bundles an accessory later in the title stays a device.
ACCESSORY_PHRASE = re.compile(
    r'\b(?:mouse ?pads?|mousepads?|stickers?|decals?|skins?|cooling pads?|'
    r'charger cases?|charging cases?|cases?|covers?|screen (?:protectors?|guards?)|'
    r'tempered glass|back (?:covers?|skins?)|flip covers?|pouch(?:es)?|holsters?|'
    r'arm ?bags?|armbands?|watch (?:straps?|bands?)|straps?|'
    r'(?:charging |data |usb )?cables?|chargers?|charging adapters?|adapters?|'
    r'power ?banks?|holders?|stands?|mounts?|brackets?|sleeves?|'
    r'laptop (?:bags?|backpacks?|sleeves?|stands?|skins?|tables?)|backpacks?|'
    r'stylus(?: pens?)?|lens protectors?|camera (?:lens )?protectors?|'
    r'selfie sticks?|tripods?|ring lights?|replacement (?:batter(?:y|ies)|ear ?pads?)|'
    r'ear ?(?:pads?|cushions?|tips?|hooks?)|keyboard covers?|remote controls?|'
    r'wall mounts?|tv (?:covers?|stands?|brackets?|cabinets?)|docks?|dongles?|hubs?)\b', re.I)
COMPATIBLE_FOR = re.compile(
    r'\b(?:compatible (?:for|with)|for (?:apple |samsung |google |the )?'
    r'(?:iphone|galaxy|pixel|oneplus|redmi|realme|vivo|oppo|macbook|laptops?|'
    r'smartphones?|mobile phones?|phones?|tablets?|ipads?|smart ?watch(?:es)?|'
    r'headphones?|earbuds?|airpods|tvs?|cameras?))\b', re.I)
# Device head-nouns that, when they lead the title, make it the device.
DEVICE_HEAD = re.compile(
    r'\b(?:smartphones?|mobile phones?|laptops?|notebook computers?|macbooks?|'
    r'chromebooks?|tablets?|ipads?|televisions?|smart ?tvs?|smart ?watch(?:es)?|'
    r'cameras?|dslrs?|headphones?|earphones?|ear ?buds?|iphone|galaxy|pixel|redmi|oneplus|macbook|thinkpad|ideapad|vivobook)\b', re.I)


def _lead(name):
    return re.split(r'[|;]', str(name or ''), maxsplit=1)[0][:160]


@lru_cache(maxsize=_TOKEN_CACHE_MAXSIZE)
def _token_set(text):
    """Word tokens plus naive singulars, for trigger-word fast paths.
    primary_identity and accessory_evidence tokenize the same lead
    title; sharing the cached set halves that work per pool row."""
    tokens = set(re.findall(r'[a-z]+', text))
    tokens |= {t[:-1] for t in tokens if t.endswith('s') and len(t) > 3}
    return frozenset(tokens)


_ACCESSORY_TRIGGER_WORDS = frozenset('''
    mouse pad sticker decal skin cooling charger charging case cover screen
    protector guard tempered glass back flip pouch holster arm bag armband
    watch strap band cable adapter power bank holder stand mount bracket
    sleeve backpack stylus lens selfie tripod ring light replacement ear
    keyboard remote wall tv dock dongle hub table
    '''.split())


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def _accessory_evidence_cached(name, category, product_type):
    return tuple(_accessory_evidence_uncached(name, category, product_type))


def accessory_evidence(name, category=None, product_type=None):
    return list(_accessory_evidence_cached(
        str(name or ''), category, product_type))


def _accessory_evidence_uncached(name, category=None, product_type=None):
    """Reasons this record is an accessory, or [] if no positive evidence.

    "Compatible for X" / "case for X" always wins over the device name it
    references. An accessory phrase only counts in the lead phrase and only
    when no device head-noun precedes it (a laptop sold with a sleeve in a
    later clause is still a laptop)."""
    reasons = []
    for field in (category, product_type):
        if 'accessor' in str(field or '').casefold():
            reasons.append('accessory category/product_type')
            break
    lead = _lead(name)
    if not reasons:
        # Fast path: no accessory trigger word and no compatibility
        # phrasing means the big phrase regex cannot match.
        low = lead.casefold()
        tokens = _token_set(low)
        if not tokens & _ACCESSORY_TRIGGER_WORDS and \
                'compatible' not in low and ' for ' not in low:
            return reasons
    if COMPATIBLE_FOR.search(lead):
        reasons.append('compatible-for device phrasing')
    m = ACCESSORY_PHRASE.search(lead)
    if m:
        before = lead[:m.start()]
        device = DEVICE_HEAD.search(before)
        # A model/device mention inside a compatibility phrase is not a
        # device head-noun ("Charger Case for Apple iPhone 13").
        # Short titles ending in the accessory noun are the accessory
        # ("iPhone 13 Case"); longer device titles bundling one are not.
        tail = lead[m.end():].strip(' -–—,()')
        # Trailing colour/finish words do not make it a device title
        # ("iPhone 15 Back Cover Case Black").
        tail_words = [w for w in re.findall(r'[a-z]+', tail.casefold())
                      if not _COLOUR_RE.fullmatch(w)]
        short_tail = len(lead.split()) <= 7 and not tail_words
        # "Laptop Mouse Pad" / "Phone Case": device word compounded directly
        # onto the accessory noun names the accessory, not the device.
        compound = device and not lead[device.end():m.start()].strip(' -')
        # "<model> back cover / case" with no device spec evidence is the
        # accessory for that model, not the device.
        model_accessory = bool(re.search(
            r'\b(?:iphone|galaxy|pixel|redmi|oneplus|ipad)\s*\d', before,
            re.I)) and m.group(0).casefold() in (
                'case', 'cases', 'cover', 'covers', 'back cover',
                'back covers', 'flip cover', 'flip covers') and not re.search(
                r'\b(?:\d+\s*gb\s*(?:ram|storage)|\d{4,5}\s*mah|smartphone|'
                r'mobile phone)\b', lead, re.I)
        if not device or compound or COMPATIBLE_FOR.search(lead) \
                or short_tail or model_accessory:
            reasons.append('accessory phrase: ' + m.group(0).casefold())
    return reasons


def is_accessory(name, category=None, product_type=None):
    return bool(accessory_evidence(name, category, product_type))


# A ₹1-₹5 recorded price headlines cheapest-first browse in Groceries /
# Beauty / Home & Kitchen (2026-12-30 staging audit). It is a placeholder
# until proven otherwise: demoted + flagged in default browse, never
# deleted or repriced. Explicit price_asc sorting still shows it in order.
PLACEHOLDER_PRICE_INR = 5


def placeholder_price(price, currency='INR'):
    if str(currency or 'INR').upper() != 'INR':
        return False
    try:
        return 0 < float(price) <= PLACEHOLDER_PRICE_INR
    except (TypeError, ValueError):
        return False


def implausible_price(category, price, currency='INR'):
    if placeholder_price(price, currency):
        return True
    floor = IMPLAUSIBLE_FLOOR_INR.get(category)
    if floor is None or str(currency or 'INR').upper() != 'INR':
        return False
    try:
        return 0 < float(price) < floor
    except (TypeError, ValueError):
        return False


def _attr_number(product, key):
    attrs = product.get('attributes') or {}
    entry = attrs.get(key)
    if isinstance(entry, dict) and entry.get('number') is not None:
        return float(entry['number'])
    specs = product.get('specs') or {}
    raw = specs.get(key)
    if raw is not None:
        m = re.search(r'\d+(?:\.\d+)?', str(raw))
        if m:
            return float(m.group(0))
    return None


def _text(product):
    specs = product.get('specs') or {}
    original = product.get('original_specifications') or {}
    return ' '.join([str(product.get('name') or ''), str(product.get('brand') or '')]
                    + [str(v) for v in specs.values()]
                    + [str(v) for v in original.values()]).casefold()


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def _cpu_tier_text(t):
    return _cpu_tier_uncached(t)


def cpu_tier(product):
    """0 = below modern minimum (Celeron/Pentium/Atom), 2+ = Core i3/Ryzen 3
    class or better, None = not recorded. Never inferred from price."""
    return _cpu_tier_text(_text(product))


def _cpu_tier_uncached(t):
    if re.search(r'\b(?:celeron|pentium|atom|mediatek (?:mt|8788)|kompanio)\b', t):
        return 0
    if re.search(r'\b(?:core i[579]\b|i[579]-|ryzen [579]\b|apple m[1-9]\b|m[1-9] chip|snapdragon (?:7|8))', t):
        return 3
    if re.search(r'\b(?:core i3\b|i3-|ryzen 3\b|athlon|core ultra|snapdragon (?:6|7s))', t):
        return 2
    if re.search(r'\b(?:core i|ryzen)\b', t):
        return 2
    return None


def use_case_gate(product, priorities):
    """Minimum-spec gate for stated use cases.

    Returns {'use_case', 'status': pass|below|unknown, 'missing': [...]} or
    None when no gated use case was requested. 'below' means recorded
    evidence contradicts the minimum; 'unknown' means evidence is absent.
    Neither is silently treated as a pass."""
    wanted = {str(p).casefold() for p in (priorities or ())}
    category = product.get('category')
    if wanted & {'coding', 'programming'} and category == 'Laptops':
        missing, below = [], []
        ram = _attr_number(product, 'ram_gb')
        if ram is None:
            m = re.search(r'(\d+)\s*gb\s*(?:ram|ddr[345])', _text(product))
            ram = float(m.group(1)) if m else None
        if ram is None:
            missing.append('RAM not recorded (coding minimum 8 GB)')
        elif ram < 8:
            below.append(f'recorded RAM {ram:g} GB is below the 8 GB coding minimum')
        tier = cpu_tier(product)
        if tier is None:
            missing.append('processor not recorded (coding needs a modern CPU)')
        elif tier < 2:
            below.append('recorded processor is below Core i3/Ryzen 3 class')
        t = _text(product)
        if re.search(r'\bemmc\b', t) and not re.search(r'\bssd\b', t):
            below.append('recorded storage is eMMC, not SSD')
        elif not re.search(r'\bssd\b', t):
            missing.append('SSD not recorded')
        status = 'below' if below else 'unknown' if missing else 'pass'
        return {'use_case': 'coding', 'status': status, 'missing': below + missing}
    if wanted & {'photography', 'camera'} and category == 'Smartphones':
        mp = _attr_number(product, 'rear_camera_mp')
        t = _text(product)
        evidence = mp is not None or bool(re.search(
            r'\b(?:ois|telephoto|ultrawide|ultra-wide|\d+\s*mp)\b', t))
        if evidence:
            return {'use_case': 'photography', 'status': 'pass', 'missing': []}
        return {'use_case': 'photography', 'status': 'unknown',
                'missing': ['no camera evidence in recorded specifications']}
    return None


def budget_band_score(price, max_price):
    """0..1 value signal that prefers using the stated budget well instead
    of rewarding the cheapest record in the pool. Over-budget scores 0
    (such rows are filtered out before ranking anyway)."""
    try:
        price, max_price = float(price), float(max_price)
    except (TypeError, ValueError):
        return 0.5
    if max_price <= 0 or price > max_price:
        return 0.0
    ratio = price / max_price
    if ratio >= 0.5:
        return 0.75 + 0.25 * (ratio - 0.5) / 0.5
    if ratio >= 0.3:
        return 0.45 + 0.3 * (ratio - 0.3) / 0.2
    return 0.1 + 0.35 * ratio / 0.3


# Colour / finish vocabulary seen in live duplicate shortlist slots
# (Galaxy A35 Awesome Navy vs Awesome Iceblue, Galaxy M06 colour pairs).
# Finish prefixes (Awesome/Mint/Blazing/...) only count as colour words
# here because variant_key is used solely to collapse shortlist slots;
# model, size, gender, RAM and storage tokens are always kept.
_COLOUR_PHRASES = (
    'ice blue', 'navy blue', 'sky blue', 'mint green', 'forest green',
    'rose gold', 'jet black', 'pearl white', 'snow white', 'cloud white',
    'space grey', 'space gray', 'titanium grey', 'titanium gray',
    'phantom black', 'mystic white', 'aura glow', 'cosmic black',
    'stellar black', 'lunar silver', 'solar red', 'twilight purple',
    'ocean blue', 'sea green', 'olive green', 'sage green', 'coral pink',
    'blush pink', 'hot pink', 'dark blue', 'light blue', 'dark green',
    'light green', 'charcoal grey', 'charcoal gray', 'slate grey',
    'slate gray', 'awesome navy', 'awesome iceblue', 'awesome lilac',
    'awesome peach', 'awesome lemon', 'awesome mint', 'blazing black',
    'mint green', 'glacier blue', 'sunrise copper', 'midnight blue',
    'starlight silver', 'graphite grey', 'graphite gray', 'royal blue',
    'electric blue', 'baby blue', 'powder blue', 'deep blue')
_COLOURS = (r'black|white|blue|green|red|pink|purple|grey|gray|silver|gold|'
            r'yellow|orange|brown|beige|teal|violet|maroon|navy|cream|ivory|'
            r'midnight|starlight|graphite|lavender|mint|peach|rose|iceblue|'
            r'awesome|blazing|glacier|titanium|phantom|mystic|aura|cosmic|'
            r'stellar|lunar|solar|twilight|dusk|dawn|coral|burgundy|olive|'
            r'sage|lilac|mauve|champagne|bronze|copper|platinum|pearl|opal|'
            r'onyx|jet|snow|cloud|sky|ocean|forest|emerald|ruby|sapphire|'
            r'amber|charcoal|slate|khaki|tan|lemon|lime|aqua|cyan|magenta|'
            r'indigo|turquoise|fuchsia|crimson|scarlet|azure|cobalt|'
            r'blush|sunrise|sunset|aurora|nebula|matte|glossy|gradient|'
            r'royal|darkblue|lightblue|navyblue|skyblue|transparent|clear')
_COLOUR_RE = re.compile(r'\b(?:' + '|'.join(
    re.escape(p) for p in sorted(_COLOUR_PHRASES, key=len, reverse=True))
    + r'|' + _COLOURS + r')\b')


def extract_colour(name, product=None):
    """Recorded colour/finish label for variant display, or None."""
    product = product or {}
    for source in (product, product.get('specs') or {},
                   product.get('attributes') or {}):
        if not isinstance(source, dict):
            continue
        for key in ('colour', 'color'):
            value = source.get(key)
            if isinstance(value, dict):
                value = value.get('value')
            if value and str(value).strip().casefold() not in (
                    'unknown', 'none', 'nan'):
                return str(value).strip()
    return _colour_from_name(str(name or ''))


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def _colour_from_name(name):
    m = _COLOUR_RE.search(name.casefold())
    return m.group(0).title() if m else None


_PAREN_RE = re.compile(r'\(([^)]*)\)')
_PAREN_KEEP_RE = re.compile(r'\b\d+(?:\.\d+)?\s*(?:gb|tb)\b[^,)]*')
_COLOUR_WORD_RE = re.compile(r'\bcolou?r\b')
_NONALNUM_RE = re.compile(r'[^a-z0-9]+')


# Connectors carry no variant identity. Live Lava A2 pair (2026-12-30
# PR #8): identical titles except "... | 9 Regional Languages - Dark
# Blue" vs "... | and 9 Regional Languages - Blue" -- the stray "and"
# split the variant key, so the colour pair took two browse slots.
_VARIANT_STOPWORDS = frozenset(
    'and with for the a an of in on by &'.split())


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def variant_key(name):
    """Colour-variant identity: same product in another colour is one
    shortlist slot. Size, gender, storage and model tokens are kept."""
    t = str(name or '').casefold()
    # Parenthetical colour/spec bundles: drop the colour phrase but keep
    # any RAM/storage tokens recorded inside the same parentheses.
    if '(' in t:
        def _paren(m):
            inner = _COLOUR_RE.sub(' ', m.group(1))
            keep = _PAREN_KEEP_RE.findall(inner)
            return ' ' + ' '.join(keep) + ' '
        t = _PAREN_RE.sub(_paren, t)
    t = _COLOUR_RE.sub(' ', t)
    if 'colo' in t:
        t = _COLOUR_WORD_RE.sub(' ', t)
    t = _NONALNUM_RE.sub(' ', t)
    return ' '.join(w for w in t.split()
                    if w not in _VARIANT_STOPWORDS)


# Generic device/feature descriptor words that duplicate listings add or
# drop freely ("Keypad Mobile Phone with Torch" vs "Feature Phone").
# They are removed only for the near-duplicate key in dedupe_variants,
# which additionally requires the same category, a model token (with a
# digit), compatible brand/specs and a near-identical price -- so a
# different model, capacity or bundle price never merges through it.
# Discriminators (pro/plus/max/ultra/lite/mini, capacities, sizes,
# gender, pack counts, single-vs-dual SIM wording) are NOT generic.
_GENERIC_DESCRIPTOR_WORDS = frozenset('''
    keypad feature mobile smartphone phone cellphone handset dual sim
    new latest edition device wireless wired
    '''.split())


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def _near_key_from_variant(vkey):
    tokens = [w for w in vkey.split()
              if w not in _GENERIC_DESCRIPTOR_WORDS]
    if not tokens or not any(any(ch.isdigit() for ch in w)
                             for w in tokens):
        return None
    return ' '.join(tokens)


def _near_variant_key(name):
    """variant_key minus generic descriptors, or None when the title
    has no model-like token (containing a digit) to anchor identity."""
    return _near_key_from_variant(variant_key(name))


def _spec_signature(product):
    """RAM/storage/size discriminators from recorded specs, so two
    variants whose titles omit them are never merged across capacities.
    A missing value is absent from the signature; dedupe_variants treats
    absent-vs-recorded as compatible (not a conflict), so a Lava A2
    'Dark Blue' row with a recorded RAM and a 'Blue' row without one
    still share one slot, while 4 GB vs 6 GB rows never merge."""
    attrs = product.get('attributes') or {}
    specs = product.get('specs') or {}
    original = product.get('original_specifications') or {}
    if not attrs and not specs and not original:
        return ()
    parts = []
    for key in ('ram_gb', 'storage_gb', 'size', 'capacity_l'):
        value = None
        for src in (attrs, specs, original):
            if src.get(key) not in (None, ''):
                value = src[key]
                break
        if value not in (None, ''):
            if isinstance(value, dict):
                value = value.get('value', value.get('number'))
            if value not in (None, ''):
                # '4', '4 GB' and '4.0' are the same recorded capacity;
                # format differences must not split a variant slot
                # (only a genuinely different number does).
                text = str(value).strip().casefold()
                number = None
                if key in ('ram_gb', 'storage_gb', 'capacity_l'):
                    try:
                        text = f"{float(text):g}"
                    except ValueError:
                        number = re.search(r'\d+(?:\.\d+)?', text)
                if number and key in ('ram_gb', 'storage_gb',
                                      'capacity_l'):
                    text = f"{float(number.group(0)):g}"
                parts.append((key, text))
    return tuple(parts)


def variant_signature(product):
    return (product.get('category'), variant_key(product.get('name')),
            _spec_signature(product))


# Public alias: master precomputes this once per pool row ('_spec_sig')
# so dedupe passes do not recompute it per pass.
spec_signature = _spec_signature


def _near_price_match(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return a > 0 and b > 0 and abs(a - b) <= max(1.0, 0.01 * max(a, b))


def _brand_compatible(a, b):
    brand_a = normalize_brand(a.get('brand'))
    brand_b = normalize_brand(b.get('brand'))
    return (not brand_a or not brand_b
            or brand_a.casefold() == brand_b.casefold())


def dedupe_variants(products):
    """One slot per model+specs; colour/finish-only duplicates collapse
    into the first (best-ranked) row, keeping their colour/price/id in
    ``variant_options`` so no recorded variant is hidden. Price is not
    part of the exact key: live A35 colour rows differed by ₹78.

    Near-duplicates whose titles differ only by generic descriptors
    ("Lava A2 Smartphone Dark Blue" vs "Lava A2 Mobile Phone Blue")
    also share one slot, but only with the same category, a model
    token, compatible brand/recorded specs and a near-identical price,
    so a different model, capacity or bundle never merges."""
    seen, seen_near, out = {}, {}, []
    for p in products:
        category = p.get('category')
        # Pool rows carry precomputed identity flags (row_identity_flags:
        # index 6 variant key, 7 near key); other rows compute as before.
        flags = p.get('_identity')
        if flags:
            vkey, near = flags[6], flags[7]
        else:
            vkey = variant_key(p.get('name'))
            near = _near_key_from_variant(vkey)
        signature = p.get('_spec_sig')
        if signature is None:
            signature = _spec_signature(p)
        key = (category, vkey)
        near_key = (category, near) if near else None
        kept = None
        if vkey:
            for entry in seen.get(key, ()):
                candidate, candidate_sig = entry
                if all(candidate_sig.get(k, v) == v
                       for k, v in signature):
                    kept = candidate
                    # Remember merged specs so a later conflicting
                    # variant cannot merge through a spec-less row.
                    if signature:
                        entry[1] = {**candidate_sig, **dict(signature)}
                    break
        if kept is None and near_key:
            for entry in seen_near.get(near_key, ()):
                candidate, candidate_sig = entry
                if not _brand_compatible(candidate, p):
                    continue
                if not _near_price_match(candidate.get('price'),
                                         p.get('price')):
                    continue
                if all(candidate_sig.get(k, v) == v
                       for k, v in signature):
                    kept = candidate
                    if signature:
                        entry[1] = {**candidate_sig, **dict(signature)}
                    break
        if kept is not None:
            option = {'id': p.get('id'), 'name': p.get('name'),
                      'colour': extract_colour(p.get('name'), p),
                      'price': p.get('price'),
                      'currency': p.get('currency') or 'INR'}
            kept.setdefault('variant_options', []).append(option)
            kept['variant_count'] = len(kept['variant_options']) + 1
            colours = [extract_colour(kept.get('name'), kept)] + [
                o['colour'] for o in kept['variant_options']]
            kept['variant_colours'] = list(dict.fromkeys(
                c for c in colours if c))
            continue
        kept = dict(p)
        entry = [kept, dict(signature)]
        seen.setdefault(key, []).append(entry)
        if near_key:
            seen_near.setdefault(near_key, []).append(entry)
        out.append(kept)
    return out


def dedupe_variant_count(products):
    """len(dedupe_variants(products)) without building variant options.

    Count-only passes (facet strict count, slider count, q count) over
    thousands of rows otherwise pay per-merge colour extraction and
    kept-row copying for a number. Merge decisions -- exact key,
    near key, spec-signature compatibility and its remembered merged
    specs, brand compatibility, near price -- are identical to
    dedupe_variants; only the bookkeeping output differs."""
    seen, seen_near, count = {}, {}, 0
    for p in products:
        category = p.get('category')
        flags = p.get('_identity')
        if flags:
            vkey, near = flags[6], flags[7]
        else:
            vkey = variant_key(p.get('name'))
            near = _near_key_from_variant(vkey)
        signature = p.get('_spec_sig')
        if signature is None:
            signature = _spec_signature(p)
        key = (category, vkey)
        near_key = (category, near) if near else None
        # Fast path: first sighting of both keys cannot merge.
        if key not in seen and (near_key is None
                                or near_key not in seen_near):
            entry = [p, dict(signature)]
            seen[key] = [entry]
            if near_key:
                seen_near[near_key] = [entry]
            count += 1
            continue
        kept = None
        if vkey:
            for entry in seen.get(key, ()):
                if all(entry[1].get(k, v) == v for k, v in signature):
                    kept = entry
                    if signature:
                        entry[1] = {**entry[1], **dict(signature)}
                    break
        if kept is None and near_key:
            for entry in seen_near.get(near_key, ()):
                if not _brand_compatible(entry[0], p):
                    continue
                if not _near_price_match(entry[0].get('price'),
                                         p.get('price')):
                    continue
                if all(entry[1].get(k, v) == v for k, v in signature):
                    kept = entry
                    if signature:
                        entry[1] = {**entry[1], **dict(signature)}
                    break
        if kept is not None:
            continue
        entry = [p, dict(signature)]
        seen.setdefault(key, []).append(entry)
        if near_key:
            seen_near.setdefault(near_key, []).append(entry)
        count += 1
    return count


_BRAND_ALIASES = {'hewlett-packard': 'HP', 'hewlett packard': 'HP',
                  'dell-inspiron': 'Dell', 'dell inspiron': 'Dell',
                  'dell latitude': 'Dell', 'lenovo ideapad': 'Lenovo',
                  'lenovo thinkpad': 'Lenovo', 'hp pavilion': 'HP',
                  'life digital': 'LifeDigital', 'lifedigital': 'LifeDigital',
                  'boat': 'boAt', 'oneplus': 'OnePlus', 'iqoo': 'iQOO',
                  'poco': 'POCO', 'oppo': 'OPPO', 'asus': 'Asus'}
_JUNK_BRANDS = {'great', 'best', 'new', 'premium', 'generic', 'unknown',
                'unbranded', 'compatible', 'for', 'the', 'smart', 'pro',
                'ultra', 'india', 'online', 'store', 'official', 'men',
                'women', 'pack', 'combo', 'set', 'with', 'and', 'by'}


def normalize_brand(raw):
    """Canonical brand label, or None for junk facet labels (audit: 'Great',
    'HP2000-'). Model-like labels collapse to their maker only when the
    maker prefix is unambiguous."""
    if not raw:
        return None
    b = re.sub(r'[-_\s]+$', '', str(raw).strip()).strip()
    key = b.casefold()
    if key in _BRAND_ALIASES:
        return _BRAND_ALIASES[key]
    if key in _JUNK_BRANDS or len(b) < 2 or b.isdigit():
        return None
    if re.match(r'^(?:for|compatible|with)\b', b, re.I):
        return None
    m = re.fullmatch(r'(hp|dell|lenovo|asus|acer|msi)[- ]?[a-z]*\d{3,}[-a-z0-9]*', key)
    if m:
        return {'hp': 'HP', 'dell': 'Dell', 'lenovo': 'Lenovo', 'asus': 'Asus',
                'acer': 'Acer', 'msi': 'MSI'}[m.group(1)]
    if re.fullmatch(r'[a-z]{1,4}\d{2,}', key):
        return None
    return b


def format_inr(value, currency='INR'):
    """Indian digit grouping, no trailing .00 (audit: ₹24,990.00)."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return 'Price not recorded'
    sign = '-' if n < 0 else ''
    int_part, frac = f'{abs(n):.2f}'.split('.')
    head, tail = int_part[:-3], int_part[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    grouped = ','.join(groups + [tail]) if groups else tail
    symbol = '₹' if str(currency).upper() == 'INR' else str(currency).upper() + ' '
    return f"{sign}{symbol}{grouped}{'' if frac == '00' else '.' + frac}"


# ---------------------------------------------------------------------------
# Primary-item identity (2026-12-30 all-category audit).
#
# The actual product being sold is distinguished from a compatible device
# name, an included accessory, a brand word ("Calvin Klein Jeans" backpack),
# a use case ("lapdesk for couch/sofa") and a feature ("monitor with
# headphone output", "printer with extended warranty"). Only explicit,
# high-confidence object evidence returns a candidate; anything weaker
# returns None (unknown, not a guess) so callers can flag it uncertain.
# Legitimate bundles stay the device: an accessory named after the device
# head-noun in a later clause never overrides the primary object.
# This supersedes the narrow watch-band guard from branch
# audit/catalog-identity-20261230 (9dd1241): watch straps/bands/chargers are
# covered here and by ACCESSORY_PHRASE above; that branch is not present in
# this worktree, so nothing is duplicated.
# ---------------------------------------------------------------------------

def _ident(category, product_type, reason, confidence='high'):
    return {'candidate_category': category, 'candidate_type': product_type,
            'confidence': confidence, 'uncertain': confidence == 'uncertain',
            'reason': reason,
            'is_accessory': product_type.endswith('Accessories') or
            product_type in ('Device Accessories', 'Watch Accessories',
                             'Footwear Accessories', 'Appliance Accessories',
                             'TV Accessories', 'Camera Accessories', 'Stylus',
                             'Power Accessories', 'Gaming Accessories')}


# Brand phrases whose words are not garment/product types.
_BRAND_WORDS = re.compile(
    r'\b(?:calvin klein jeans|tommy jeans|guess jeans|ck jeans|'
    r'calvin klein|tommy hilfiger|apple pencil)\b', re.I)
_PHONE_MODEL = re.compile(
    r'\b(?:iphone\s*\d{1,2}|galaxy\s+[amsfz]\d{1,3}|galaxy\s+z\s+(?:fold|flip)\s*\d|'
    r'(?:redmi|realme|vivo|oppo|iqoo|oneplus|pixel|moto|motorola|poco|infinix|'
    r'tecno|narzo|nord|nothing phone)\s+(?:[a-z]+\s+){0,3}[a-z]?\d+[a-z]?)\b', re.I)
_LAPTOP_MODEL = re.compile(
    r'\b(?:macbook|chromebook|thinkpad|ideapad|vivobook|zenbook|omnibook|'
    r'yoga\s+(?:slim|book|pro)|inspiron|latitude|pavilion|victus|omen|nitro|'
    r'aspire|swift|legion|loq|tuf\s+gaming|rog\s+strix|gram\s+\d|surface laptop)\b', re.I)
_SPEC_EVIDENCE = re.compile(
    r'\b(?:\d+\s*gb\s*(?:ram|lpddr|ddr[345])|\d+\s*(?:gb|tb)\s*(?:ssd|hdd|storage)|'
    r'intel|ryzen|snapdragon|core\s+(?:i[3579]|ultra)|apple\s+m[1-9]|win(?:dows)?\s*11|'
    r'\d{4,5}\s*mah|amoled|oled\s+display)\b', re.I)
_ACCESSORY_HEAD = re.compile(
    r'\b(?:case|cover|protector|guard|tempered glass|holster|pouch|bumper|'
    r'charger|charging cable|cable|adapter|adaptor|holder|stand|bracket|mount|'
    r'sleeve|strap|band|skin|sticker|decal|mouse ?pad|cooling pad|arm ?bag|'
    r'armband|power ?bank|replacement|compatible)\b', re.I)


_RX_CACHE = {}


def _rx(pattern):
    compiled = _RX_CACHE.get(pattern)
    if compiled is None:
        compiled = _RX_CACHE[pattern] = re.compile(pattern, re.I)
    return compiled


def _before(pattern, text):
    return _rx(pattern).search(text)


# Words that can make a special-object / accessory / plan rule fire in
# primary_identity. A title with none of these is decided by the device
# fast path only; keep this set a superset of every such rule's keywords.
_IDENTITY_TRIGGER_WORDS = frozenset('''
    remote holder stand organiser organizer tablet slate stylus pen pencil
    shoe liners liner insoles insole inserts lapdesk desk fan capture finger
    sleeves sleeve gadget electronics organizer ring light counter tally
    japa mantra watch smartwatch strap straps band bands charger chargers
    charging case cases cover covers guard guards protector protectors coin
    button cell batteries battery power bank diapers diaper face wash mask
    masks underwear trunks briefs boxers innerwear backpack backpacks
    handbag handbags sling duffel tote bag bags memory flash drive drives
    card cards cable cables cord cords adapter adapters adaptor adaptors
    converter converters dongle dongles hub hubs desktop printer printers
    cartridge cartridges toner toners monitor monitors landline corded
    warranty protection insurance plan plans amc replacement compatible
    holster pouch bumper skin sticker decal mousepad cooling armband
    armbands mount mounts bracket brackets dock docks tripod selfie
    lipstick lip makeup kajal mascara eyeliner foundation blush nail
    polish paint gloss balm wiper wipers glue adhesive tablets ayurvedic
    table tables mouse pad pads arm cushion cushions tips hooks ear
    stickers skins decals pouches holsters bumpers tripods
    herbal soundbar soundbars splitter splitters cooler coolers
    '''.split())


def primary_identity(name, category=None, product_type=None):
    """High-confidence primary-object identity, or None when unknown.

    Returns {candidate_category, candidate_type, confidence, uncertain,
    reason, is_accessory}. 'uncertain' confidence is used only for an
    explicit-but-ambiguous object (e.g. a plain digital watch that could be
    a smartwatch); callers must not treat it as a confirmed reclassification.
    """
    title = str(name or '').strip()
    if not title:
        return None
    lead = _lead(title)
    low = lead.casefold()
    # Brand words are not product types; strip them before object matching
    # (but remember Apple Pencil, which is itself the stylus product).
    apple_pencil = 'pencil' in low and bool(
        re.search(r'\bapple pencil\b', low))
    stripped = _BRAND_WORDS.sub(' ', lead) if any(
        w in low for w in ('calvin', 'tommy', 'guess', 'ck jeans',
                           'apple pencil')) else lead
    slow = stripped.casefold()

    def has(pattern, text=None):
        return _rx(pattern).search(text if text is not None else slow)

    # Fast path (perf P1, 2026-12-30): a clear device title with none of
    # the accessory/plan/other-object trigger words cannot match any of
    # the special-object rules below, so it resolves with a handful of
    # regexes instead of ~50. Any trigger word falls through to the full
    # rule chain unchanged. This is what makes a cold 17k-row Laptops
    # identity scan affordable on a small instance.
    tokens = _token_set(slow)
    if not tokens & _IDENTITY_TRIGGER_WORDS:
        if has(r'\b(?:laptops?|netbooks?)\b'):
            return _ident('Laptops', 'Laptops',
                          'genuine laptop (model/noun with spec evidence)')
        phone_m = _PHONE_MODEL.search(slow)
        if phone_m and (_SPEC_EVIDENCE.search(title)
                        or category == 'Smartphones'):
            return _ident('Smartphones', 'Smartphones',
                          'genuine smartphone model with spec evidence; '
                          'esports/sports wording is a feature, not the type')
        if has(r'\b(?:smart ?watch(?:es)?|fitness bands?)\b'):
            return _ident('Smartwatches', 'Smartwatches',
                          'genuine smartwatch/fitness wearable')
        if has(r'\b(?:ear ?buds?|tws|airpods)\b'):
            return _ident('Headphones', 'Earbuds',
                          'earbuds are personal audio')
        if has(r'\b(?:headphones?|headsets?|earphones?|neckbands?)\b') \
                and not has(r'\bheadphone\s+(?:output|jack|port)\b'):
            typ = 'Earphones' if has(
                r'\b(?:earphones?|neckbands?)\b') else 'Headphones'
            return _ident('Headphones', typ,
                          'headphones/earphones are personal audio')

    # --- Standalone plan vs physical product with included warranty. ---
    physical = has(r'\b(?:printer|desktop|laptop|notebook|macbook|television|'
                   r'smart tv|led tv|refrigerator|washing machine|air conditioner|'
                   r'smartphone|mobile phone|tablet|monitor)\b')
    plan = has(r'\b(?:extended warranty|protection plan|warranty plan|'
               r'accidental damage protection|insurance plan|service plan|'
               r'annual maintenance contract|amc plan)\b')
    if plan:
        if not physical or plan.start() < physical.start():
            return _ident('Services & Plans', 'Protection Plans',
                          'standalone warranty/protection plan is the product')
        # Physical product with an included warranty: fall through so the
        # physical object rules below decide; never a plan.

    # --- Specific accessory / non-device objects (audit evidence). ---
    if has(r'\b(?:ac|air conditioner)\b.{0,40}\bremote\s+(?:holder|stand|organiser|organizer)\b') or \
       has(r'\bremote\s+(?:holder|stand)\b'):
        return _ident('Home & Kitchen', 'Appliance Accessories',
                      'remote holder/stand is an appliance accessory, not an air conditioner')
    if has(r'\bremote(?:\s+control)?\b.{0,40}\bcompatible\s+(?:for|with)\b') or \
       has(r'\b(?:replacement|spare|universal)\b.{0,60}\bremote(?:\s+control)?\b') or \
       has(r'\bremote control for\b') or \
       has(r'\b(?:ac|air conditioner)\s+remote(?:\s+control)?\b') or \
       has(r'\bremote(?:\s+control)?\s+for\s+(?:ac|air conditioner|tv|television)\b'):
        return _ident('Home & Kitchen', 'Appliance Accessories',
                      'replacement/compatible remote is an accessory, not the appliance')
    if has(r'\b(?:lcd writing (?:tablet|pad)|writing tablet|magic slate)\b'):
        return _ident('Books & Stationery', 'Writing Boards',
                      'LCD writing board is stationery, not a tablet computer')
    stylus_m = has(r'\b(?:digital stylus|stylus pen|active pen|'
                   r'smart pen for (?:ipad|tablet))\b')
    if apple_pencil or (stylus_m and not re.search(
            r'\b(?:tablet|ipad|galaxy tab|redmi pad|xiaomi pad)\b',
            slow[:stylus_m.start()])):
        # A tablet sold with pen support is still a tablet; only a stylus
        # named as the lead object (or Apple Pencil) is the accessory.
        return _ident('Computer Accessories', 'Stylus',
                      'digital stylus/accessory, not stationery')
    if has(r'\bshoe\s+(?:liners?|insoles?|inserts?|socks? for shoes)\b') or \
       has(r'\b(?:insoles?|shoe care|shoe polish|shoe cleaner|shoe rack|shoe laces)\b'):
        return _ident('Fashion Accessories', 'Footwear Accessories',
                      'shoe liner/insole/care item, not footwear')
    if has(r'\blap\s?desk\b'):
        return _ident('Furniture', 'Lap Desks',
                      'lapdesk is the primary object; couch/sofa is use context')
    if has(r'\b(?:pc\s+case fan|case fan|cabinet fan|cooling fan for (?:pc|cabinet|computer))\b'):
        return _ident('Computer Accessories', 'Cooling Fans',
                      'PC case fan is computer hardware, not sports/fitness')
    if has(r'\b(?:video\s+)?capture card\b|\bgame capture device\b'):
        return _ident('Computer Accessories', 'Capture Cards',
                      'video capture card is gaming hardware, not a toy/game')
    if has(r'\b(?:thumb\s*&\s*)?finger sleeves?\b'):
        return _ident('Computer Accessories', 'Gaming Accessories',
                      'gaming finger sleeve is a gaming accessory, not a toy/game')
    if has(r'\b(?:gadget|electronics?|tech)\s+organi[sz]er\b') or \
       has(r'\borgani[sz]er\s+(?:case|pouch|bag)\b'):
        return _ident('Computer Accessories', 'Device Accessories',
                      'gadget-organizer pouch/case, not earphones')
    if has(r'\bring light\b'):
        return _ident('Computer Accessories', 'Photography Accessories',
                      'LED ring light is a photography accessory, not makeup')
    if has(r'\b(?:tally|japa|mantra)\s+counter\b') or \
       has(r'\bdigital electronic\b.{0,40}\bcounter\b'):
        return _ident('Other Electronics', 'Counters',
                      'electronic tally counter, not a fashion accessory')
    # Watch accessories before any watch-device rule (prior narrow fix).
    if has(r'\b(?:watch|smartwatch|smart watch|fitness band)\s+'
           r'(?:usb\s+|magnetic\s+|fast\s+|silicone\s+|charging\s+)*'
           r'(?:straps?|bands?|chargers?|charging cables?|cases?|covers?|'
           r'screen (?:guards?|protectors?))\b') or \
       has(r'\b(?:strap|band|charger|charging cable|case|cover)\s+'
           r'(?:compatible\s+)?for\s+(?:apple\s+|samsung\s+|galaxy\s+|noise\s+|boat\s+)?'
           r'(?:watch|smart ?watch|fitness band|colorfit)\b'):
        return _ident('Computer Accessories', 'Watch Accessories',
                      'watch strap/band/charger/case is an accessory, not a watch')
    if has(r'\b(?:coin batter(?:y|ies)|button cell batter(?:y|ies))\b'):
        return _ident('Computer Accessories', 'Watch Accessories',
                      'coin/button-cell batteries are accessories')
    if has(r'\bpower ?banks?\b') and not has(r'\b(?:smartphone|mobile phone|laptop)\b.{0,30}\bwith\b'):
        m = has(r'\bpower ?banks?\b')
        head = slow[:m.start()]
        if not re.search(r'\b(?:smartphone|mobile phone|laptop|tablet)\b', head):
            return _ident('Computer Accessories', 'Chargers',
                          'power bank is a charging accessory, not a phone')
    battery_m = has(r'\b(?:aa|aaa|alkaline|rechargeable|ni-?mh|lithium)\b.{0,30}\bbatter(?:y|ies)\b') or \
       has(r'\bbatter(?:y|ies)\b.{0,40}\b(?:pack of|for (?:toys?|remotes?|clocks?|devices?))\b')
    if battery_m and not re.search(
            r'\b(?:fan|lamp|light|torch|speaker|headphones?|earbuds?|watch|'
            r'phone|laptop|tablet|toy|car|drill)\b', slow[:battery_m.start()]):
        if has(r'\b(?:for|replacement)\b.{0,40}\b(?:camera|dslr|laptop|phone|watch)\b'):
            return _ident('Computer Accessories', 'Device Accessories',
                          'replacement battery for a device is an accessory')
        return _ident('Other Electronics', 'Batteries',
                      'batteries are the primary product, not toys/games')
    if has(r'\bdiapers?\b'):
        return _ident('Baby Care', 'Diapers',
                      'diapers belong to canonical Baby Care')
    if has(r'\b(?:face wash|face mask|sheet mask|facial cleanser)\b'):
        return _ident('Beauty & Personal Care', 'Skincare',
                      'face wash/mask is personal care, not a fashion accessory')
    if has(r'\b(?:lipsticks?|lip\s+(?:colou?r|gloss|balm|crayon)|'
           r'nail\s+(?:polish|paint)|kajal|eyeliner|mascara|'
           r'liquid foundation|compact powder|makeup(?:\s+brush(?:es)?)?|'
           r'blush(?:er)?)\b') and not has(
            r'\b(?:holder|organi[sz]er|stand|case|pouch|bag)\b'):
        return _ident('Beauty & Personal Care', 'Makeup',
                      'makeup/lip colour is beauty, not footwear or fashion')
    if has(r'\b(?:underwear|trunks|briefs|boxers|innerwear)\b'):
        return _ident('Clothing', 'Innerwear',
                      'underwear/trunks are clothing, not fashion accessories')
    # Backpack/bag is the object even when a brand word or "laptop" (the
    # thing it carries) precedes it. A laptop sold with a bag names the
    # laptop first with spec evidence, handled by the laptop rule order:
    # only claim the bag when no laptop spec evidence is present.
    if has(r'\b(?:backpacks?|handbags?|sling bags?|duffel bags?|tote bags?)\b') and \
       not _SPEC_EVIDENCE.search(title):
        return _ident('Fashion Accessories', 'Bags',
                      'backpack/bag is the primary object; brand word and '
                      'carried-device word are not the product type')

    if has(r'\b(?:micro[ -]?sd(?:hc|xc)?|sdhc|sdxc|memory cards?|flash drives?|pen drives?)\b'):
        return _ident('Computer Accessories', 'Storage Devices',
                      'memory/flash card is storage, not the camera/device it fits')
    cable_m = has(r'\b(?:charging cables?|data cables?|usb(?: [a-c])? cables?|'
                  r'hdmi cables?|audio cables?|cords?)\b')
    if not cable_m:
        # Adapter/converter/dongle/hub only as the lead object, never as
        # an included part ("wiper blade, comes with quick-clip adapter",
        # "fountain pen with refill converter").
        lead_obj = has(r'\b(?:adapters?|adaptors?|converters?|dongles?|usb hubs?)\b')
        if lead_obj and len(slow[:lead_obj.start()].split()) <= 3 and \
           not re.search(r'\b(?:with|comes with|includes?)\b',
                         slow[:lead_obj.start()]):
            cable_m = lead_obj
    if cable_m:
        device_m = has(r'\b(?:laptops?|macbooks?|smartphones?|mobile phones?|'
                       r'tablets?|ipads?|cameras?|televisions?|smart tvs?)\b')
        included = re.search(r'\b(?:with|comes with|includes?|in[- ]box)\b',
                             slow[:cable_m.start()])
        if not included and (not device_m or cable_m.start() < device_m.start()):
            return _ident('Computer Accessories', 'Cables',
                          'cable/cord/adapter is the primary object; the '
                          'device named after it is compatibility')
    # --- Physical devices / hardware. ---
    if has(r'\b(?:all-in-one|aio)\b.{0,30}\b(?:desktop|pc|computer)\b') or \
       has(r'\b(?:mac mini|desktop computer|mini pc|desktop pc)\b'):
        return _ident('Other Electronics', 'Desktops',
                      'desktop computer (no Desktops category in the 27)')
    if has(r'\bprojectors?\b') and not has(r'\b(?:smartphone|mobile phone)\b.{0,20}\bwith\b.{0,20}\bprojector\b'):
        return _ident('Other Electronics', 'Projectors',
                      'projector is the primary product, not a smartphone')
    if has(r'\b(?:landline|corded phone|caller id phone)\b'):
        return _ident('Other Electronics', 'Landline Phones',
                      'landline/corded phone, not a smartphone')
    if has(r'\b(?:feature phone|keypad phone|basic phone)\b'):
        return _ident('Other Electronics', 'Feature Phones',
                      'feature/keypad phone, separated from smartphones')
    if has(r'\b(?:ink\s+)?(?:cartridges?|toners?)\b.{0,40}\bprinters?\b'):
        return _ident('Computer Accessories', 'Device Accessories',
                      'printer cartridge/toner is a consumable accessory')
    printer_m = has(r'\bprinters?\b')
    if printer_m and not has(r'\b(?:printer|ink)\s+(?:cartridge|stand|cover|cable)\b') \
            and not _ACCESSORY_HEAD.search(slow[:printer_m.start()]) \
            and not re.search(r'\b(?:paper|sheets?|ink bottle|cartridge|toner)\b',
                              slow[:printer_m.start()]):
        return _ident('Computer Accessories', 'Printers',
                      'physical printer, even when a warranty is included')
    monitor_m = has(r'\bmonitors?\b')
    if monitor_m and not has(r'\b(?:monitor|display)\s+(?:stand|mount|arm|cover)\b') \
            and not _ACCESSORY_HEAD.search(slow[:monitor_m.start()]) \
            and not re.search(r'\b(?:smart ?watch|watch|phone|laptop|tablet|'
                              r'health|spo2|heart rate|sleep|fitness)\b',
                              slow[:monitor_m.start()]):
        return _ident('Computer Accessories', 'Monitors',
                      'monitor is the primary object; headphone output is a feature')
    # Genuine laptop: model or laptop noun + spec evidence, and no accessory
    # head-noun before it ("laptop bag/sleeve/stand" is not a laptop).
    laptop_m = has(r'\b(?:laptops?|notebook computers?|netbooks?)\b') or _LAPTOP_MODEL.search(slow)
    if laptop_m:
        before = slow[:laptop_m.start()]
        after = slow[laptop_m.end():laptop_m.end() + 24]
        accessory_compound = re.match(
            r'\s*(?:bags?|backpacks?|sleeves?|stands?|skins?|tables?|chargers?|'
            r'adapters?|covers?|cooling pads?|mouse ?pads?|stickers?)\b', after)
        if not accessory_compound and not _ACCESSORY_HEAD.search(before):
            if _SPEC_EVIDENCE.search(title) or has(r'\b(?:laptops?|netbooks?)\b'):
                return _ident('Laptops', 'Laptops',
                              'genuine laptop (model/noun with spec evidence)')
    tablet_m = has(r'\b(?:ipad|galaxy tab|redmi pad|xiaomi pad|oneplus pad|'
                   r'realme pad|lenovo (?:tab|yoga tab)|honor pad|oppo pad)\b')
    if tablet_m and re.search(r'\b(?:display|screen|ram|storage|snapdragon|'
                              r'processor|chip|\d+\s*gb|inch|cm)\b', title, re.I) \
            and not _ACCESSORY_HEAD.search(slow[:tablet_m.start()]) \
            and not re.search(r'\b(?:tempered glass|screen (?:protector|guard)|'
                              r'case|cover|sleeve|stand|holder)\b',
                              slow[tablet_m.end():tablet_m.end() + 40]):
        return _ident('Tablets', 'Tablets',
                      'genuine tablet model with display/spec evidence')
    if has(r'\btablets?\b') and re.search(
            r'\b(?:\d+(?:\.\d+)?\s*(?:inch|inches)|\d+\s*gb\s*ram|wi-?fi|'
            r'android|display|storage)\b', title, re.I) \
            and not _ACCESSORY_HEAD.search(slow[:has(r'\btablets?\b').start()]):
        return _ident('Tablets', 'Tablets',
                      'tablet computer with display/spec evidence')
    # Genuine smartphone: model + phone spec evidence, no accessory head.
    phone_m = _PHONE_MODEL.search(slow)
    if phone_m and (_SPEC_EVIDENCE.search(title) or category == 'Smartphones'):
        before = slow[:phone_m.start()]
        if not _ACCESSORY_HEAD.search(before) and \
           not re.search(r'\b(?:case|cover|charger|cable|strap|holder|stand)\b',
                         slow[phone_m.end():phone_m.end() + 30]):
            return _ident('Smartphones', 'Smartphones',
                          'genuine smartphone model with spec evidence; '
                          'esports/sports wording is a feature, not the type')
    if has(r'\b(?:tv\s+)?(?:wall mounts?|brackets?|stands?|covers?|cabinets?)\b.{0,40}\b(?:tv|television)\b') or \
       has(r'\btv\s+(?:wall mounts?|brackets?|stands?|covers?|cabinets?|remote)\b'):
        return _ident('Computer Accessories', 'TV Accessories',
                      'TV mount/stand/cover is an accessory, not a television')
    if has(r'\b(?:smart tv|led tv|oled tv|qled tv|google tv|android tv|televisions?)\b') and \
       re.search(r'\b\d{2,3}\s*(?:inch|inches|cm)\b', title, re.I):
        return _ident('Televisions', 'Televisions',
                      'genuine television; bundled remote/warranty are included accessories')
    watch_m = has(r'\b(?:smart ?watch(?:es)?|fitness bands?)\b') or \
        has(r'\bgarmin\b.{0,40}\b(?:forerunner|vivoactive|venu|fenix|instinct|epix)\b')
    if watch_m:
        before_watch = re.sub(r'fitness bands?', ' ', slow[:watch_m.start()])
        if not _ACCESSORY_HEAD.search(before_watch):
            return _ident('Smartwatches', 'Smartwatches',
                          'genuine smartwatch/fitness wearable')
    if has(r'\b(?:mirrorless|dslr)\b.{0,40}\bcameras?\b') or \
       has(r'\bsony alpha\b') or \
       has(r'\bcameras?\b.{0,60}\b(?:\d+\s*mp|interchangeable lens|aps-c|full frame)\b') or \
       (has(r'\bcameras?\b') and re.search(
           r'\b(?:\d+(?:\.\d+)?\s*mp|1080p|2k|4k|8k|cctv|security camera|'
           r'action camera|spy camera|night vision|optical zoom|sensor)\b',
           title, re.I)):
        if not _ACCESSORY_HEAD.search(slow) and not re.search(
                r'\b(?:card|cable|cord|adapter|battery|cover|case|mount|tripod|protector|bag|'
                r'junction box|dummy|fake|wipes?|cleaner)\b', slow):
            return _ident('Cameras', 'Cameras', 'genuine camera with sensor/lens evidence')
    if has(r'\b(?:headphones?|audio)\b.{0,30}\bsplitters?\b') or has(r'\bsound ?bars?\b'):
        if has(r'\bsound ?bars?\b'):
            return _ident('Other Electronics', 'Soundbars',
                          'soundbar is home audio, not a computer speaker')
        return _ident('Computer Accessories', 'Cables',
                      'headphone splitter is a cable/accessory, not headphones')
    if has(r'\b(?:ear ?buds?|tws|airpods)\b'):
        m = has(r'\b(?:ear ?buds?|tws|airpods)\b')
        audio_evidence = re.search(
            r'\b(?:drivers?|playtime|bluetooth|anc|latency|spatial audio|'
            r'wireless|charging case)\b', title, re.I)
        if audio_evidence or not _ACCESSORY_HEAD.search(slow[:m.start()]):
            if not re.search(r'\b(?:case|cover|pouch)\s+(?:for|compatible)\b', slow):
                return _ident('Headphones', 'Earbuds', 'earbuds are personal audio')
    if has(r'\b(?:headphones?|headsets?|earphones?|neckbands?)\b'):
        m = has(r'\b(?:headphones?|headsets?|earphones?|neckbands?)\b')
        if not _ACCESSORY_HEAD.search(slow[:m.start()]) and \
           not re.search(r'\bheadphone\s+(?:output|jack|port)\b', slow) and \
           not (re.search(r'\b(?:carrying case|case|cover|stand|holder|pouch)\b',
                          slow[m.end():m.end() + 30]) and not re.search(
               r'\b(?:drivers?|bluetooth|wireless|playtime|anc|battery)\b',
               title, re.I)):
            typ = 'Earphones' if m.group(0).casefold().startswith(('earphone', 'neckband')) else 'Headphones'
            return _ident('Headphones', typ, 'headphones/earphones are personal audio')
    if has(r'\b(?:phone|mobile(?:phone)?)\s+cooler\b'):
        return _ident('Computer Accessories', 'Device Accessories',
                      'phone cooler is a phone accessory')
    if has(r'\b(?:adhesive|glue)\b') and len(slow.split()) <= 12:
        return _ident('Tools & Hardware', 'Adhesives',
                      'adhesive/glue is the primary product')
    if has(r'\bwiper blades?\b'):
        return _ident('Automotive', 'Wiper Blades', 'wiper blade is an automotive part')
    if has(r'\b(?:ayurvedic|herbal)\b.{0,40}\btablets?\b') or \
       has(r'\bpack of \d+ tablets\b'):
        return _ident('Beauty & Personal Care', 'Wellness',
                      'medicinal tablets, not a tablet computer')
    return None


# Category pairs where a candidate in one is not a leakage error for the
# other at type level only (same shelf, different label). Kept empty by
# design: cross-category leakage target is zero on confirmed fixtures, so
# every candidate/current mismatch is reported, never silently forgiven.
_COMPATIBLE_PAIRS = set()


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def _primary_identity_cached(name, category, product_type):
    ident = primary_identity(name, category, product_type)
    return tuple(sorted(ident.items())) if ident else None


def cached_primary_identity(name, category=None, product_type=None):
    """primary_identity with a bounded cache for category-browse scans
    (17k-row Laptops browse must not re-run every regex per request)."""
    cached = _primary_identity_cached(str(name or ''), category,
                                      product_type)
    return dict(cached) if cached else None


def identity_mismatch(name, category, product_type=None):
    """Primary-identity candidate when it disagrees with the stored
    category (or, within a category, with a known-wrong product_type such
    as lapdesk-as-Sofas). None when identity agrees or is unknown."""
    ident = cached_primary_identity(name, category, product_type)
    if not ident or ident['uncertain']:
        return None
    if ident['candidate_category'] != category and \
       (category, ident['candidate_category']) not in _COMPATIBLE_PAIRS:
        return dict(ident, scope='category')
    if product_type and ident['candidate_type'] != product_type and \
       ident['candidate_category'] == category and \
       product_type not in (category, 'Unclassified'):
        # Only flag type-level disagreement for the audited wrong-type
        # patterns, not for every subtype synonym.
        wrong_types = {'Sofas', 'Jeans', 'Shoes', 'Makeup', 'Stationery',
                       'Air Conditioners', 'Protection Plans',
                       'Other Fashion'}
        if product_type in wrong_types:
            return dict(ident, scope='type')
    return None


# ---------------------------------------------------------------------------
# Accessory retrieval (2026-12-30 staging: chat "iPhone 15 case" routed to
# Computer Accessories/Device Accessories but returned 0 products, while
# cases are stored under Smartphones/Fashion Accessories/Other with
# cover/back-cover wording). An explicit accessory query searches across
# stored categories by primary-object identity + device compatibility;
# it must return actual accessories or an honest empty, never the device.
# ---------------------------------------------------------------------------

_ACCESSORY_KINDS = (
    ('lens_protector', r'\b(?:(?:camera )?lens (?:protectors?|guards?|glass)|camera (?:lens )?protectors?)\b'),
    ('screen_protector', r'\b(?:screen (?:protectors?|guards?|glass)|tempered glass|(?<!lens )(?<!camera lens )glass protectors?)\b'),
    ('case', r'\b(?:back (?:covers?|cases?)|flip covers?|cases?|covers?|bumpers?|holsters?|pouch(?:es)?)\b'),
    ('powerbank', r'\bpower ?banks?\b'),
    ('charger', r'\b(?:chargers?|charging adapters?)\b'),
    ('cable', r'\b(?:charging cables?|data cables?|usb cables?|cables?)\b'),
    ('strap', r'\b(?:watch (?:straps?|bands?)|straps?|bands?)\b'),
    ('holder', r'\b(?:holders?|stands?|mounts?|brackets?)\b'),
    ('sleeve', r'\b(?:sleeves?|laptop bags?|backpacks?)\b'),
)
_KIND_TITLE = {
    'case': r'\b(?:back (?:covers?|cases?)|flip covers?|cases?|covers?|bumpers?|holsters?|pouch(?:es)?)\b',
    'screen_protector': r'\b(?:screen (?:protectors?|guards?|glass)|tempered glass|(?<!lens )(?<!camera lens )glass protectors?)\b',
    'lens_protector': r'\b(?:(?:camera )?lens (?:protectors?|guards?|glass)|camera (?:lens )?protectors?)\b',
    'powerbank': r'\bpower ?banks?\b',
    'charger': r'\b(?:chargers?|charging adapters?)\b',
    'cable': r'\b(?:charging cables?|data cables?|usb cables?|cables?)\b',
    'strap': r'\b(?:watch (?:straps?|bands?)|straps?|bands?)\b',
    'holder': r'\b(?:holders?|stands?|mounts?|brackets?)\b',
    'sleeve': r'\b(?:sleeves?|laptop bags?|backpacks?|bags?)\b',
}
_DEVICE_MODEL = re.compile(
    r'\b(?:iphone\s*\d{1,2}(?:\s*(?:pro max|pro|plus|mini|e))?|'
    r'galaxy\s+[amsfz]\d{1,3}(?:\s*(?:ultra|plus|fe))?|'
    r'pixel\s*\d{1,2}(?:\s*(?:pro xl|pro|a))?|'
    r'redmi\s+(?:note\s+)?\d{1,2}[a-z]?(?:\s*(?:pro|plus))?|'
    r'(?:oneplus|realme|vivo|oppo|iqoo|poco|moto(?:rola)?|nothing)\s+'
    r'(?:[a-z]+\s+)?[a-z]?\d+[a-z]?(?:\s*(?:pro|plus|ultra|lite|fe))?|'
    r'ipad(?:\s+(?:pro|air|mini))?(?:\s*\d{1,2})?|macbook(?:\s+(?:air|pro))?)\b',
    re.I)


def _tokens(text):
    text = re.sub(r'(?i)(iphone|pixel)(\d+)', r'\1 \2', str(text or ''))
    return re.findall(r'[a-z0-9]+', text.casefold())


@lru_cache(maxsize=4096)
def _parse_accessory_query_cached(query):
    parsed = _parse_accessory_query_uncached(query)
    return (parsed['kind'], parsed['device']) if parsed else None


def parse_accessory_query(query):
    parsed = _parse_accessory_query_cached(str(query or ''))
    return {'kind': parsed[0], 'device': parsed[1]} if parsed else None


def _parse_accessory_query_uncached(query):
    """{'kind', 'device'} for an explicit accessory query, else None.

    'iPhone 15 case' -> case + 'iphone 15'. A bare device query
    ('iPhone 13') and a device-with-accessory bundle query are not
    accessory queries."""
    q = ' '.join(_tokens(query))
    if not q:
        return None
    kind = next((k for k, pat in _ACCESSORY_KINDS if re.search(pat, q)), None)
    if not kind:
        return None
    device = _DEVICE_MODEL.search(q)
    if device:
        return {'kind': kind, 'device': ' '.join(device.group(0).split())}
    # Generic accessory query ("phone case", "watch strap"): compatibility
    # is the remaining device noun, matched loosely in titles.
    rest = q
    for _k, pat in _ACCESSORY_KINDS:
        rest = re.sub(pat, ' ', rest)
    rest = [t for t in rest.split() if t not in (
        'for', 'compatible', 'with', 'the', 'a', 'an', 'best', 'good')]
    if rest and rest[0] in ('phone', 'mobile', 'smartphone', 'watch',
                            'smartwatch', 'laptop', 'tablet', 'ipad'):
        return {'kind': kind, 'device': rest[0]}
    return None


# Accessory sub-types by primary accessory noun in the title: a
# "Camera Lens Protector Case Cover" is a protector that mentions a
# case, while a "Back Cover Case with Tempered Glass" is a case bundle.
# Case queries must rank real cases above protectors (2026-12-30 chat
# ranked lens/screen protectors #1-3 for "iPhone 15 case").
#
# PR #8 live failure: "Case-Mania(R) Military-Grade Gorilla Tempered
# Glass Screen Protector Compatible for iPhone 15 / iPhone 16 ..." was
# classified as a *case* because the brand prefix contains the word
# "Case" and first-noun-wins picked it over "Tempered Glass Screen
# Protector". Search still looked pure because relevance scoring buried
# it; chat scoring (value/rating) promoted the cheap protector to #1
# and Best Overall. Fixes: accessory nouns inside a leading hyphenated
# brand compound (Case-Mania, Cover-King) or a leading two-word brand
# ("Case Mania ...") are not the product noun, "case-friendly" is
# protector marketing, and a specific protector phrase beats a generic
# case/cover mention unless the title is a case bundle ("Case Cover
# with Tempered Glass", "Back Cover + Screen Protector", combo).
_PROTECTOR_KINDS = frozenset(('screen_protector', 'lens_protector'))
_SUBTYPE_PATTERNS = (
    ('lens_protector',
     re.compile(r'\b(?:(?:camera )?lens (?:protectors?|guards?|glass)|'
                r'camera (?:lens )?protectors?)\b', re.I)),
    ('screen_protector',
     re.compile(r'\b(?:screen (?:protectors?|guards?|glass)|'
                r'tempered(?: glass)?|(?<!lens )(?<!camera lens )glass protectors?)\b', re.I)),
    ('case', re.compile(
        r'\b(?:back (?:covers?|cases?)|flip covers?|cases?|covers?|'
        r'bumpers?|holsters?|pouch(?:es)?|wallets?)\b', re.I)),
    ('powerbank', re.compile(r'\bpower ?banks?\b', re.I)),
    ('charger', re.compile(
        r'\b(?:chargers?|charging adapters?)\b', re.I)),
    ('cable', re.compile(
        r'\b(?:charging cables?|data cables?|usb cables?|cables?|cords?)\b',
        re.I)),
    ('strap', re.compile(r'\b(?:watch (?:straps?|bands?)|straps?|bands?)\b',
                         re.I)),
    ('holder', re.compile(r'\b(?:holders?|stands?|mounts?|brackets?)\b',
                          re.I)),
    ('sleeve', re.compile(r'\b(?:sleeves?|laptop bags?|backpacks?|bags?)\b',
                          re.I)),
)
_BRAND_COMPOUND_RE = re.compile(
    r'^\s*[A-Za-z]+(?:-[A-Za-z]+)+[®™]?(?=[\s,:(]|$)')
_BRAND_ACCESSORY_WORDS = frozenset(
    'case cover strap holder sleeve pouch bumper wallet'.split())
_BUNDLE_CONNECTOR_RE = re.compile(
    r'\b(?:with|and|includes?|including|free|combo|bundle)\b|[+&]', re.I)


def _subtype_matches(lead):
    """All (start, end, kind) accessory-noun matches in the lead title,
    minus brand-prefix and marketing mentions that are not the product."""
    protector = next((m for _k, pat in _SUBTYPE_PATTERNS[:2]
                      if (m := pat.search(lead))), None)
    brand_span = None
    compound = _BRAND_COMPOUND_RE.match(lead)
    if compound and _BRAND_ACCESSORY_WORDS & set(
            re.findall(r'[a-z]+', compound.group(0).casefold())):
        brand_span = compound.span()
    matches = []
    for kind, pattern in _SUBTYPE_PATTERNS:
        for m in pattern.finditer(lead):
            if brand_span and kind not in _PROTECTOR_KINDS and \
                    brand_span[0] <= m.start() < brand_span[1]:
                continue  # "Case" in Case-Mania is the brand, not a case
            if kind == 'case':
                tail = lead[m.end():m.end() + 12].casefold()
                if tail.startswith(('-friendly', ' friendly')):
                    continue  # case-friendly tempered glass
                if m.start() == 0 and protector and \
                        protector.start() > m.end():
                    # Leading two-word brand: "Case Mania Tempered
                    # Glass ..." -- a real case title continues with
                    # cover/for/with/device wording, not a brand word.
                    nxt = re.match(r'\s+([A-Za-z]+)', lead[m.end():])
                    if nxt and nxt.group(1).casefold() not in (
                            'cover', 'case', 'for', 'with', 'compatible',
                            'iphone', 'samsung', 'apple', 'phone',
                            'mobile', 'back', 'flip', 'silicone',
                            'transparent', 'clear', 'hard', 'soft',
                            'leather', 'designer', 'printed'):
                        continue
            if kind == 'charger' and re.match(
                    r'\s+(?:cases?|covers?)\b', lead[m.end():], re.I):
                continue  # a charger case is a case, not a charger
            matches.append((m.start(), m.end(), kind))
    return sorted(matches)


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def accessory_subtype(name):
    """Primary accessory sub-type of the title, or None.

    A specific protector phrase (tempered glass / screen or lens
    protector) is the primary item unless a case noun precedes it as a
    bundle ("Case Cover with Tempered Glass"). Otherwise the first
    accessory noun wins, ignoring brand-prefix mentions."""
    lead = _lead(name)
    matches = _subtype_matches(lead)
    if not matches:
        return None
    protector = next((m for m in matches if m[2] in _PROTECTOR_KINDS),
                     None)
    case = next((m for m in matches if m[2] == 'case'), None)
    if protector and case:
        if case[0] < protector[0] and (
                _BUNDLE_CONNECTOR_RE.search(lead[case[1]:protector[0]])
                or re.search(r'\b(?:combo|bundle)\b', lead, re.I)):
            return 'case'
        return protector[2]
    return matches[0][2]


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def protector_subtypes(name):
    """Protector sub-kinds named in the lead title, as a frozenset.

    A combo title ("Screen Protector + Camera Lens Protector") names
    both; it is an exact match for either query, ranked below a pure
    single-subtype title. A case bundle that merely includes a
    protector is not a protector (primary subtype is 'case')."""
    if accessory_subtype(name) not in _PROTECTOR_KINDS:
        return frozenset()
    return frozenset(m[2] for m in _subtype_matches(_lead(name))
                     if m[2] in _PROTECTOR_KINDS)


def accessory_subtype_rank(name, kind):
    """0 when the title's primary sub-type is exactly the requested
    accessory kind, 1 for a different accessory sub-type. Protector
    granularity: for a screen-protector query a pure screen protector
    (0) ranks above a screen+lens combo (1), above a pure lens
    protector (2), above any other accessory (3); symmetrically for a
    lens-protector query."""
    if not kind:
        return 0
    name = str(name or '')
    if kind in _PROTECTOR_KINDS:
        kinds = protector_subtypes(name)
        if kinds == {kind}:
            return 0
        if kind in kinds:
            return 1
        if kinds:
            return 2
        return 3
    return 0 if accessory_subtype(name) == kind else 1


_ACCESSORY_KIND_LABELS = {
    'case': 'case/cover', 'screen_protector': 'screen protector',
    'lens_protector': 'lens protector',
    'charger': 'charger', 'powerbank': 'power bank', 'cable': 'cable', 'strap': 'strap/band',
    'holder': 'holder/stand', 'sleeve': 'sleeve/bag'}


def filter_exact_accessory(rows, kind):
    """Exact sub-type rows only, when any exist in the pool.

    A case query must not surface a tempered-glass protector at all
    while real cases are recorded (not merely rank it lower, where a
    cheap protector can still take a shortlist/Best Overall slot).
    When no exact sub-type exists the pool is returned unchanged so
    callers can show the near accessory with an honest label instead
    of an empty result or a substituted device."""
    if not kind or not rows:
        return rows
    if kind in _PROTECTOR_KINDS:
        # Pure exact and screen+lens combos are exact; the opposite
        # pure protector is dropped while any exact row exists.
        exact = [r for r in rows
                 if accessory_subtype_rank_for_row(r, kind) <= 1]
    else:
        exact = [r for r in rows
                 if (r['_identity'][8]
                     if r.get('_identity')
                     and r['_identity'][8] is not _SUBTYPE_PENDING
                     else accessory_subtype(str(r.get('name') or '')))
                 == kind]
    return exact if exact else rows


def accessory_subtype_rank_for_row(row, kind):
    """accessory_subtype_rank using a pool row's precomputed flags
    (index 8 accessory sub-type, 9 protector sub-kinds) when present.
    A pending sub-type (no accessory evidence) resolves through the
    lru-cached classifier, exactly as the unflagged path."""
    flags = row.get('_identity')
    if not flags or flags[8] is _SUBTYPE_PENDING:
        return accessory_subtype_rank(str(row.get('name') or ''), kind)
    if not kind:
        return 0
    if kind in _PROTECTOR_KINDS:
        kinds = flags[9]
        if kinds == {kind}:
            return 0
        if kind in kinds:
            return 1
        if kinds:
            return 2
        return 3
    return 0 if flags[8] == kind else 1


def accessory_mismatch_label(name, kind):
    """Honest label when a shown accessory is not the requested
    sub-type (only reachable when no exact sub-type was recorded)."""
    subtype = accessory_subtype(str(name or ''))
    if not kind or subtype == kind:
        return None
    shown = _ACCESSORY_KIND_LABELS.get(subtype, 'different accessory')
    wanted = _ACCESSORY_KIND_LABELS.get(kind, kind)
    return (f'Not a {wanted}: this is a {shown}, shown because no '
            f'exact {wanted} match is recorded')


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def accessory_match(name, kind, device):
    """True when the title is that accessory for that device.

    Compatibility is the exact model phrase in the title: an iPhone 15
    Pro case is not an iPhone 15 case (and vice versa), a charger case
    is not a phone case, and the phone itself never matches."""
    title = ' '.join(_tokens(name))
    if not title or not re.search(_KIND_TITLE.get(kind, r'(?!)'), title):
        return False
    if kind == 'case' and re.search(
            r'\b(?:charger|charging|earbuds?|airpods?|headphones?)\s+'
            r'(?:cases?|covers?)\b', title) and not re.search(
            r'\b(?:back cover|flip cover|phone case|mobile case)\b', title):
        return False
    if kind == 'case' and re.search(
            r'\b(?:screen (?:protectors?|guards?)|tempered glass)\b', title) \
            and not re.search(r'\b(?:cases?|covers?|bumpers?)\b', title):
        return False
    if not accessory_evidence(name):
        return False
    device_tokens = _tokens(device)
    title_tokens = title.split()
    if len(device_tokens) == 1:
        return device_tokens[0] in title_tokens or (
            device_tokens[0] in ('phone', 'mobile', 'smartphone')
            and bool(re.search(r'\b(?:iphone|galaxy|pixel|redmi|phone|'
                               r'mobile|smartphone)\b', title)))
    for start in range(len(title_tokens) - len(device_tokens) + 1):
        if title_tokens[start:start + len(device_tokens)] != device_tokens:
            continue
        after = title_tokens[start + len(device_tokens):]
        # Base model is not Pro/Plus/Mini/Max/Ultra/FE/e unless the base
        # model is also listed separately in the same title.
        if device_tokens[-1].isdigit() and after and after[0] in (
                'pro', 'plus', 'mini', 'max', 'ultra', 'fe', 'e'):
            continue
        return True
    return False


def _exclusion_from_ident(ident, requested_category, product_type,
                          accessory_plain):
    """browse_exclusion decision from an already-computed primary
    identity (ident as cached_primary_identity returns, or None) and
    plain accessory-evidence flag. Single source of the quarantine
    rules so precomputed pool flags cannot drift from browse_exclusion."""
    if not requested_category:
        return None
    mismatch = None
    if ident and not ident['uncertain']:
        if ident['candidate_category'] != requested_category and \
           (requested_category, ident['candidate_category']) \
                not in _COMPATIBLE_PAIRS:
            mismatch = 'category'
        elif product_type and ident['candidate_type'] != product_type \
                and ident['candidate_category'] == requested_category \
                and product_type not in (requested_category,
                                         'Unclassified') \
                and product_type in ('Sofas', 'Jeans', 'Shoes', 'Makeup',
                                     'Stationery', 'Air Conditioners',
                                     'Protection Plans', 'Other Fashion'):
            mismatch = 'type'
    if mismatch == 'category':
        return (f"primary item is {ident['candidate_category']}/"
                f"{ident['candidate_type']}, not {requested_category}")
    if mismatch == 'type':
        return (f"primary item type is {ident['candidate_type']}, "
                f"not {product_type}")
    if requested_category in DEVICE_CATEGORIES and accessory_plain:
        return f'accessory title in device category {requested_category}'
    return None


@lru_cache(maxsize=_IDENTITY_CACHE_MAXSIZE)
def browse_exclusion(name, requested_category, product_type=None):
    """Reason a record is quarantined from strict browse of
    ``requested_category``, or None. Stored-category pollution (power
    bank as Smartphones, AC remote holder as Appliances, shoe liners as
    Footwear, face masks as Fashion, organizer as Headphones, PC case
    fan as Sports) is excluded query-time; no DB write is made and the
    record stays findable by explicit search for what it actually is."""
    if not requested_category:
        return None
    return _exclusion_from_ident(
        cached_primary_identity(name, requested_category, product_type),
        requested_category, product_type, bool(accessory_evidence(name)))


# Sentinel for flags[8]: accessory sub-type not precomputed because
# the row has no accessory evidence (the device rows that dominate
# large pools). Sub-type consumers resolve it through the lru-cached
# accessory_subtype()/protector_subtypes() on demand, so results are
# identical to eager computation; accessory-evidence rows (the ones
# accessory queries actually rank/filter) carry the exact kind.
_SUBTYPE_PENDING = object()
_EMPTY_PROTECTORS = frozenset()
# Protector sub-kind combinations are few; share one frozenset object
# per combination instead of allocating one per accessory pool row.
_PROTECTOR_SETS = {}


def _shared_protectors(kinds):
    if not kinds:
        return _EMPTY_PROTECTORS
    return _PROTECTOR_SETS.setdefault(kinds, kinds)


def row_identity_flags(name, category, product_type=None):
    """Identity decisions for one catalog pool row, computed once when
    the pool is built and reused by every facet/count/recommend/
    refinement pass over that pool (previously each pass re-ran the
    lru-cached classifiers plus their dict/list copies per row).

    Tuple layout (indices used across master/identity):
      0 primary-identity candidate category (or None)
      1 primary-identity candidate type (or None)
      2 primary identity uncertain (bool)
      3 browse_exclusion reason for the row's *stored* category
      4 accessory evidence, plain title check (bool)
      5 accessory evidence incl. stored product_type (bool)
      6 variant key
      7 near-variant key (or None)
      8 accessory sub-type kind (or None, or _SUBTYPE_PENDING when
        the row has no accessory evidence -- resolved lazily, exact)
      9 protector sub-kinds (frozenset; empty when pending)
    Immutable and shared by shallow row copies; never serialized (pool
    rows are internal, displayed rows are hydrated full records)."""
    name = str(name or '')
    ident = cached_primary_identity(name, category, product_type)
    accessory_plain = bool(accessory_evidence(name))
    # Typed evidence differs from plain only when the stored
    # product_type itself says "accessories" (see
    # _accessory_evidence_uncached); otherwise it is the same call.
    if product_type and 'accessor' in str(product_type).casefold():
        accessory_typed = bool(accessory_evidence(name, None,
                                                  product_type))
    else:
        accessory_typed = accessory_plain
    vkey = variant_key(name)
    near = _near_key_from_variant(vkey)
    if near == vkey:
        # Most titles have no generic descriptor to strip, so the near
        # key is an equal-but-distinct ~200B string; share the object.
        near = vkey
    if accessory_plain or accessory_typed:
        subtype = accessory_subtype(name)
        protectors = _shared_protectors(protector_subtypes(name))
    else:
        subtype, protectors = _SUBTYPE_PENDING, _EMPTY_PROTECTORS
    exclusion = _exclusion_from_ident(ident, category, product_type,
                                      accessory_plain)
    return (ident['candidate_category'] if ident else None,
            ident['candidate_type'] if ident else None,
            bool(ident and ident['uncertain']),
            # Few distinct reasons; intern so pool rows share one copy.
            sys.intern(exclusion) if exclusion else None,
            accessory_plain, accessory_typed, vkey, near,
            subtype, protectors)


def browse_exclusion_for_row(row, requested_category):
    """browse_exclusion for a pool row, from precomputed flags when the
    requested category is the row's stored category (the facet/count/
    recommend case). Any other requested category falls back to the
    exact classifier, because primary_identity itself is
    category-aware and flags were computed for the stored category."""
    flags = row.get('_identity')
    if flags and requested_category == row.get('category'):
        return flags[3]
    return browse_exclusion(row.get('name'), requested_category,
                            row.get('product_type'))


# ---------------------------------------------------------------------------
# Typed spec / source-field anomaly validation.
#
# Rotated smartphone source columns (display->battery, camera->display,
# Android OS in the camera field), title-vs-normalized conflicts (title
# 1TB vs normalized 512GB) and impossible quantities (nailpaint 222,000 ml)
# are quarantined as unknown. Values are never guess-corrected, swapped
# back, or rescaled: the raw value is preserved and flagged for review.
# ---------------------------------------------------------------------------

_OS_TEXT = re.compile(r'\b(?:android|ios|windows|harmonyos|no wi-?fi|bluetooth)\b', re.I)


def _num(value):
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get('number', value.get('value'))
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r'-?\d+(?:\.\d+)?', str(value).replace(',', ''))
    return float(m.group(0)) if m else None


def _field(product, *keys):
    for src in (product.get('attributes') or {}, product.get('specs') or {},
                product.get('original_specifications') or {}):
        for k in keys:
            if src.get(k) not in (None, ''):
                v = src[k]
                return v.get('value', v.get('number')) if isinstance(v, dict) else v
    return None


def spec_anomalies(product):
    """Implausible/rotated/conflicting spec values, as issue strings.

    Each issue means: quarantine that field as unknown; do not display or
    filter on it, and do not infer a corrected value."""
    issues = []
    category = product.get('category')
    name = str(product.get('name') or '')

    def flag(field, detail):
        issues.append(f'spec_anomaly:{field}: {detail} (quarantined as unknown, not corrected)')

    battery_raw = _field(product, 'battery_mah', 'battery')
    battery = _num(battery_raw)
    if battery_raw is not None and re.search(r'\b(?:inch|inches|display|amoled|oled|lcd)\b',
                                             str(battery_raw), re.I):
        flag('battery', f'battery field contains display text {battery_raw!r} (rotated source column?)')
    elif battery is not None:
        lo, hi = (500, 20000) if category in ('Smartphones', 'Tablets') else (50, 60000)
        if battery < lo or battery > hi:
            hint = 'value is in display-size range (rotated column?)' if battery < 20 else 'outside plausible mAh range'
            flag('battery_mah', f'{battery:g} mAh implausible for {category or "category"}; {hint}')
    display_raw = _field(product, 'screen_inches', 'display', 'screen_size_inches')
    display = _num(display_raw)
    if display_raw is not None and re.search(r'\b(?:mah|camera|mp\b|rear|front)\b',
                                             str(display_raw), re.I) and \
       not re.search(r'\b(?:inch|inches|cm)\b', str(display_raw), re.I):
        flag('display', f'display field contains battery/camera text {display_raw!r} (rotated source column?)')
    elif display is not None and category in ('Smartphones', 'Tablets', 'Laptops', 'Televisions'):
        lo, hi = {'Smartphones': (3.0, 9.0), 'Tablets': (6.0, 16.0),
                  'Laptops': (9.0, 20.0), 'Televisions': (18.0, 120.0)}[category]
        if display < lo or display > hi:
            hint = 'value looks like a camera MP figure (rotated column?)' if display > hi else 'below plausible display size'
            flag('screen_inches', f'{display:g} in implausible for {category}; {hint}')
    camera_raw = _field(product, 'rear_camera_mp', 'camera')
    if camera_raw is not None and _OS_TEXT.search(str(camera_raw)):
        flag('camera', f'camera field contains OS/connectivity text {camera_raw!r} (rotated source column?)')
    else:
        camera = _num(camera_raw)
        if camera is not None and category in ('Smartphones', 'Tablets', 'Cameras') and \
           not (0.3 <= camera <= 250):
            flag('rear_camera_mp', f'{camera:g} MP outside plausible camera range')
    processor_raw = _field(product, 'processor', 'cpu_name', 'cpu')
    if processor_raw is not None and re.fullmatch(
            r'\s*(?:no wi-?fi|bluetooth(?:\s*\d(?:\.\d)?)?|wi-?fi)\s*',
            str(processor_raw), re.I):
        flag('processor', f'processor field contains connectivity text {processor_raw!r}')
    ram = _num(_field(product, 'ram_gb'))
    if ram is not None and category in ('Smartphones', 'Tablets', 'Laptops') and \
       not (1 <= ram <= 128):
        flag('ram_gb', f'{ram:g} GB RAM outside plausible range')
    # Title vs normalized storage conflict (e.g. title 1TB, normalized
    # 512GB): flag both, guess neither.
    storage = _num(_field(product, 'storage_gb'))
    if storage is not None and category in ('Laptops', 'Smartphones', 'Tablets'):
        for m in re.finditer(r'\b(\d+(?:\.\d+)?)\s*(TB|GB)\b', name, re.I):
            if not re.search(r'\b(?:SSD|HDD|storage|ROM)\b',
                             name[m.end():m.end() + 16], re.I):
                continue
            title_gb = float(m.group(1)) * (1024 if m.group(2).upper() == 'TB' else 1)
            if title_gb >= 64 and abs(title_gb - storage) > 1:
                flag('storage_gb', f'title states {title_gb:g} GB storage but normalized '
                                   f'value is {storage:g} GB; conflict preserved, not guessed')
                break
    # Impossible pack quantities (e.g. nailpaint 222,000 ml).
    qty_ml = _num(_field(product, 'quantity_ml'))
    if qty_ml is not None and qty_ml > 20000:
        flag('quantity_ml', f'{qty_ml:g} ml is an impossible consumer pack quantity (unit anomaly)')
    weight_g = _num(_field(product, 'net_weight_g'))
    if weight_g is not None and weight_g > 100000:
        flag('net_weight_g', f'{weight_g:g} g is an impossible consumer pack weight (unit anomaly)')
    m = re.search(r'\b([\d,]{4,})\s*(ml|litres?|liters?)\b', name, re.I)
    if m:
        val = float(m.group(1).replace(',', ''))
        ml = val if m.group(2).casefold() == 'ml' else val * 1000
        if ml > 20000:
            flag('quantity_ml', f'title quantity {m.group(0)!r} is impossible (unit anomaly)')
    return issues
