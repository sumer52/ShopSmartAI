"""Readable display titles derived from raw catalog listing titles.

Catalog titles are often one unreadable spec blob, e.g.
"ASUS Vivobook 15,13th Gen,Intel Core i7-13620H(Intel UHD iGPU/16GB RAM/
1TB SSD/FHD/15.6\"/60Hz/.../1.7 Kg)X1502VA-BQ1298WS".

This module derives, without inventing anything:
- ``display_title``: brand/model line, generation descriptor and the
  processor when the title names one, e.g.
  "ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H".
- ``title_specs``: the remaining comma/slash/parenthesis segments as
  readable chips, in source order (display fragments such as FHD +
  15.6" + 60Hz are merged into one chip).
- ``model_code``: a trailing manufacturer code (X1502VA-BQ1298WS),
  shown small and separately instead of glued to the title.
- ``raw_title``: the original listing title, preserved verbatim for
  the details/source view. ``name`` is never rewritten, so search,
  identity classification and dedupe keep using the stored title.

A leading chat action word ("Select ...", sent by the Select-to-buy
button) is stripped from the display title. Short, already-readable
titles pass through unchanged. The frontend mirrors this parser in
shopping-ui.js for saved/recent items stored before these fields
existed; keep the two implementations behaviourally in sync.
"""
import re

_ACTION_PREFIX = re.compile(r'^(?:select|buy|purchase|order)\s+(?=\S)', re.I)
_GENERATION = re.compile(r'^\d+(?:st|nd|rd|th)\s*gen(?:eration)?$', re.I)
_PROCESSOR = re.compile(
    r'\b(?:intel\s+core|core\s+i[3579]\b|core\s+ultra|amd\s+ryzen|ryzen\s+[3579]\b'
    r'|snapdragon|dimensity|helio|exynos|apple\s+m\d|celeron|pentium|athlon)\b', re.I)
_SPEC_HINT = re.compile(
    r'\b(?:ram|ssd|hdd|storage|rom|gb|tb|mb|inch|hz|fhd|qhd|uhd|wuxga|oled|amoled|ips'
    r'|windows|keyboard|backlit|battery|wh|whr|kg|graphics|gpu|igpu|display|touchscreen'
    r'|warranty|pack\s+of|bluetooth|wi-?fi|usb|hdmi|mah|mp|camera|processor|refresh)\b'
    r'|\d\s*"|\d\s*(?:gb|tb|hz|wh|kg|mah|mp)\b', re.I)
_COLOUR = re.compile(
    r'^(?:quiet\s+|midnight\s+|space\s+|rose\s+|sky\s+|ocean\s+|forest\s+)?'
    r'(?:black|white|blue|red|green|grey|gray|silver|gold|pink|purple|brown|beige'
    r'|yellow|orange|teal|violet|cream|charcoal|graphite|ivory|maroon|navy|olive)$', re.I)
_SIZE = re.compile(r'^\d+(?:\.\d+)?\s*(?:"|inch(?:es)?)$', re.I)
_RESOLUTION = re.compile(r'^(?:fhd|hd|qhd|uhd|wuxga|2k|2\.8k|4k|oled|amoled|ips|retina)$', re.I)
_REFRESH = re.compile(r'^\d+\s*hz$', re.I)
# Spec tokens that look like model codes but are not.
_NOT_MODEL = re.compile(r'^(?:rtx|gtx|ddr\d?|usb|hdmi|wifi|wi-fi|i[3579]-|m\d|a\d{2}\b)', re.I)


def _clean(segment):
    s = re.sub(r'\s+', ' ', str(segment or '')).strip(' \t,;/|·-–—')
    s = re.sub(r'\(\s+', '(', s)
    s = re.sub(r'\s+\)', ')', s)
    s = re.sub(r'(\d(?:\.\d+)?)\s*kg\b', r'\1 kg', s, flags=re.I)
    s = re.sub(r'(\d(?:\.\d+)?)\s*whr\b', r'\1 Wh', s, flags=re.I)
    s = re.sub(r'(\d)\s*year\b', r'\1 Year', s, flags=re.I)
    s = re.sub(r'(\d)\s+"', r'\1"', s)
    return s.strip()


def _is_model_code(token):
    """Uppercase alphanumeric code with letters+digits, e.g. SM-S928B."""
    t = str(token or '').strip()
    if len(t) < 6 or not re.fullmatch(r'[A-Z0-9]+(?:-[A-Z0-9]+)*', t):
        return False
    if _NOT_MODEL.match(t):
        return False
    letters = sum(c.isalpha() for c in t)
    digits = sum(c.isdigit() for c in t)
    return letters >= 2 and digits >= 2


def _split_top(text, separators):
    """Split on separator chars at parenthesis depth 0.

    Commas between digits (1,000) are not separators.
    """
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth = max(0, depth - 1)
        elif depth == 0 and ch in separators:
            # Thousands separator (1,000) only; "15,13th Gen" still splits.
            if ch == ',' and i > 0 and text[i - 1].isdigit() \
                    and re.match(r'\d{3}(?!\d)', text[i + 1:]):
                continue
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [p for p in (x.strip() for x in parts) if p]


def _pieces(text):
    """Ordered (kind, segment) pieces; kind is text/group.

    Parenthesised/bracketed groups keep their inner separators for the
    caller; text between groups is split on commas, pipes and spaced
    dashes at the top level.
    """
    out, depth, start, group_start = [], 0, 0, None
    for i, ch in enumerate(text):
        if ch in '([':
            if depth == 0:
                group_start = i
            depth += 1
        elif ch in ')]':
            depth -= 1
            if depth == 0 and group_start is not None:
                for seg in _split_top(text[start:group_start], ',|'):
                    out.extend(('text', s) for s in re.split(r'\s+[-–—]\s+', seg) if s.strip())
                out.append(('group', text[group_start + 1:i]))
                start, group_start = i + 1, None
            elif depth < 0:
                depth = 0
    for seg in _split_top(text[start:], ',|'):
        out.extend(('text', s) for s in re.split(r'\s+[-–—]\s+', seg) if s.strip())
    return out


def _spec_parts(segment):
    """Split a spec segment on slashes when each part reads as a spec."""
    if '/' not in segment:
        return [segment]
    parts = [p.strip() for p in _split_top(segment, '/') if p.strip()]
    if len(parts) > 1 and all(_SPEC_HINT.search(p) or re.search(r'\d', p) for p in parts):
        return parts
    return [segment]


def _merge_display_fragments(specs):
    """FHD + 15.6" + 60Hz (any order) -> one chip: 15.6" FHD 60Hz."""
    kinds = []
    for s in specs:
        kinds.append('size' if _SIZE.match(s) else
                     'res' if _RESOLUTION.match(s) else
                     'hz' if _REFRESH.match(s) else None)
    present = {k for k in kinds if k}
    if len(present) < 2:
        return specs
    size = next((s for s, k in zip(specs, kinds) if k == 'size'), None)
    res = [s for s, k in zip(specs, kinds) if k == 'res']
    hz = next((s for s, k in zip(specs, kinds) if k == 'hz'), None)
    merged = ' '.join(x for x in [size, *res, hz] if x)
    out, placed = [], False
    for s, k in zip(specs, kinds):
        if k:
            if not placed:
                out.append(merged)
                placed = True
            continue
        out.append(s)
    return out


def parse_product_title(raw, model=None):
    """Parse a raw listing title into display fields (see module doc)."""
    raw_title = re.sub(r'\s+', ' ', str(raw or '')).strip()
    text = _ACTION_PREFIX.sub('', raw_title, count=1).strip()
    if not text:
        return {'display_title': '', 'raw_title': raw_title,
                'title_specs': [], 'model_code': None}

    model_code = None
    # Trailing code glued to a closing parenthesis: "...)X1502VA-BQ1298WS"
    m = re.search(r'\)\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*$', text)
    if m and _is_model_code(m.group(1)):
        model_code, text = m.group(1), text[:m.start() + 1].strip()
    # Trailing parenthesised code: "... (SM-S928B)"
    if not model_code:
        m = re.search(r'\(\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*\)\s*$', text)
        if m and _is_model_code(m.group(1)) and len(text[:m.start()].strip()) >= 8:
            model_code, text = m.group(1), text[:m.start()].strip()
    # Trailing bare code: "... Galaxy S24 SM-S928B" (not after "Core").
    if not model_code:
        m = re.search(r'[\s,]([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*$', text)
        if m and _is_model_code(m.group(1)) and len(text[:m.start()].strip()) >= 8 \
                and not re.search(r'\bcore\s*$', text[:m.start()], re.I):
            model_code, text = m.group(1), text[:m.start()].strip(' ,')

    pieces = _pieces(text)
    # Already readable: short, no spec blob. Pass through (minus any
    # extracted model code / action prefix).
    group_parts = [len(_split_top(seg, '/,')) for kind, seg in pieces if kind == 'group']
    if len(text) <= 72 and len(pieces) <= 2 and all(n <= 1 for n in group_parts):
        return {'display_title': _clean(text), 'raw_title': raw_title,
                'title_specs': [], 'model_code': model_code or _model_fallback(model)}

    base, descriptors, processor, specs = '', [], None, []
    for kind, segment in pieces:
        if kind == 'group':
            parts = [_clean(p) for p in _split_top(segment, '/,')]
            parts = [p for p in parts if p]
            if len(parts) == 1 and len(parts[0]) <= 32 and not _SPEC_HINT.search(parts[0]) \
                    and not _COLOUR.match(parts[0]):
                if _GENERATION.match(parts[0]) or base:
                    descriptors.append(parts[0])
                    continue
            for part in parts:
                specs.extend(_spec_parts(part))
            continue
        segment = _clean(segment)
        if not segment:
            continue
        if not base:
            # Processor embedded in a long first segment with no comma:
            # "ASUS Vivobook Intel Core i7-13620H ..." -> split before it.
            pm = _PROCESSOR.search(segment)
            if pm and pm.start() >= 10 and len(segment) > 60:
                base, rest = segment[:pm.start()].strip(' ,-'), segment[pm.start():]
                processor = rest
            else:
                base = segment
            continue
        if _GENERATION.match(segment):
            descriptors.append(segment)
        elif processor is None and _PROCESSOR.search(segment) and len(segment) <= 48:
            processor = segment
        else:
            specs.extend(_spec_parts(segment))

    # A still-overlong base: keep the readable head, move the tail to
    # chips so nothing from the source title is dropped.
    if len(base) > 84:
        cut = base.rfind(' ', 0, 85)
        if cut >= 24:
            tail, base = base[cut + 1:], base[:cut]
            specs = [tail] + specs
    if processor and len(processor) > 48:
        specs.insert(0, processor)
        processor = None

    display = base
    for d in descriptors:
        if d.lower() not in display.lower():
            display += f' ({d})'
    if processor and processor.lower() not in display.lower():
        if len(display) + len(processor) + 3 <= 96:
            display += f' — {processor}'
        else:
            specs.insert(0, processor)

    cleaned, seen = [], set()
    for spec in specs:
        spec = _clean(spec)
        if not spec or len(spec) > 64:
            if spec:
                # Keep long source segments readable in word chunks.
                words, chunk = spec.split(), ''
                for w in words:
                    if len(chunk) + len(w) + 1 > 56 and chunk:
                        cleaned.append(chunk)
                        chunk = w
                    else:
                        chunk = f'{chunk} {w}'.strip()
                if chunk:
                    cleaned.append(chunk)
            continue
        key = spec.lower()
        if key in seen or key == display.lower() or (model_code and key == model_code.lower()):
            continue
        seen.add(key)
        cleaned.append(spec)
    cleaned = _merge_display_fragments(cleaned)[:14]
    return {'display_title': display or _clean(text), 'raw_title': raw_title,
            'title_specs': cleaned,
            'model_code': model_code or _model_fallback(model)}


def _model_fallback(model):
    """Recorded model field, only when it is itself a code."""
    value = str(model or '').strip()
    return value if _is_model_code(value) else None


def annotate_product(product):
    """Add display-title fields to a product dict in place; returns it.

    ``name`` (the stored title) is left untouched. A recorded model
    that names a compatible device (accessories) is never promoted to
    this product's model code.
    """
    if not isinstance(product, dict) or not product.get('name'):
        return product
    model = None if product.get('model_is_compatibility') else product.get('model')
    parsed = parse_product_title(product['name'], model=model)
    product['raw_title'] = product['name']
    product['display_title'] = parsed['display_title'] or product['name']
    product['title_specs'] = parsed['title_specs']
    product['model_code'] = parsed['model_code']
    return product


def display_name(product):
    """Readable name for generated chat text; raw name as fallback."""
    if not isinstance(product, dict):
        return str(product or '')
    if product.get('display_title'):
        return product['display_title']
    if product.get('name'):
        return parse_product_title(product['name'])['display_title'] or product['name']
    return ''
