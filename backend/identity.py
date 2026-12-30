"""Product-identity guard: accessories are never devices, implausible device
prices are flagged/demoted, use-case minimum-spec gates, budget-band value,
variant dedupe, brand hygiene and Indian-format INR.

Pure functions over recorded catalog fields only. Nothing here invents a
spec, price or review: unknown evidence stays unknown and is labelled so.
Adapted from the 2026-12-30 audit fix-kit where V4 had no equivalent.
"""
import re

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


def accessory_evidence(name, category=None, product_type=None):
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
        short_tail = len(lead.split()) <= 6 and not tail
        # "Laptop Mouse Pad" / "Phone Case": device word compounded directly
        # onto the accessory noun names the accessory, not the device.
        compound = device and not lead[device.end():m.start()].strip(' -')
        if not device or compound or COMPATIBLE_FOR.search(lead) or short_tail:
            reasons.append('accessory phrase: ' + m.group(0).casefold())
    return reasons


def is_accessory(name, category=None, product_type=None):
    return bool(accessory_evidence(name, category, product_type))


def implausible_price(category, price, currency='INR'):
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


def cpu_tier(product):
    """0 = below modern minimum (Celeron/Pentium/Atom), 2+ = Core i3/Ryzen 3
    class or better, None = not recorded. Never inferred from price."""
    t = _text(product)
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


_COLOURS = (r'black|white|blue|green|red|pink|purple|grey|gray|silver|gold|'
            r'yellow|orange|brown|beige|teal|violet|maroon|navy|cream|ivory|'
            r'midnight|starlight|graphite|lavender|mint|peach|rose')


def variant_key(name):
    """Colour-variant identity: same product in another colour is one
    shortlist slot. Size, gender, storage and model tokens are kept."""
    t = str(name or '').casefold()
    t = re.sub(r'\((?:[^)]*\b(?:' + _COLOURS + r')\b[^)]*)\)', ' ', t)
    t = re.sub(r'\b(?:' + _COLOURS + r')(?:\s+colou?r)?\b', ' ', t)
    t = re.sub(r'[^a-z0-9]+', ' ', t)
    return ' '.join(t.split())


def dedupe_variants(products):
    seen, out = set(), []
    for p in products:
        key = (p.get('category'), variant_key(p.get('name')))
        if key[1] and key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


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
