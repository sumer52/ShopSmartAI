"""Plain-language layer for every chat message (2026-01-01).

One place owns how ShopSmart *talks*: short sentences, a fixed
What I found / Why / Price note / Next step shape for product answers,
readable spec names, and no internal jargon, raw keys or IDs.

Facts are never changed here. Prices stay labelled old/historical,
missing details stay missing, and nothing is invented. This module only
re-words and re-shapes text the catalog layer already produced.
"""
import re

LANGS = ("en", "hi", "te", "hinglish")

HEADINGS = {
    "en": {"found": "What I found", "why": "Why", "price": "Price note",
           "next": "Next step", "verdict": "My suggestion",
           "watch": "Watch out"},
    "hi": {"found": "मुझे क्या मिला", "why": "क्यों", "price": "कीमत की जानकारी",
           "next": "आगे क्या करें", "verdict": "मेरा सुझाव",
           "watch": "ध्यान दें"},
    "te": {"found": "నేను కనుగొన్నవి", "why": "ఎందుకు", "price": "ధర గమనిక",
           "next": "తదుపరి అడుగు", "verdict": "నా సూచన",
           "watch": "గమనించండి"},
    "hinglish": {"found": "Mujhe kya mila", "why": "Kyun",
                 "price": "Price note", "next": "Next step",
                 "verdict": "Mera suggestion", "watch": "Dhyan dein"},
}

# One short, honest price line. Said once per answer, never repeated in
# the text, the cards and a footer at the same time.
PRICE_NOTE = {
    "en": "These are old saved (historical) prices, not today's prices. "
          "Check the price and stock before you buy.",
    "hi": "ये पुरानी दर्ज (historical) कीमतें हैं, आज की कीमत नहीं। "
          "खरीदने से पहले कीमत और स्टॉक जांच लें।",
    "te": "ఇవి పాత నమోదైన (historical) ధరలు, నేటి ధరలు కాదు. "
          "కొనే ముందు ధర, స్టాక్ చూసుకోండి.",
    "hinglish": "Ye purani saved (historical) prices hain, aaj ki price nahi. "
                "Buy karne se pehle price aur stock check kar lein.",
}

NEXT_STEP = {
    "en": "Tap a product to see details. Or ask me to compare, "
          "show cheaper options, or change a filter.",
    "hi": "विवरण देखने के लिए किसी उत्पाद पर टैप करें। या तुलना, "
          "सस्ते विकल्प या फ़िल्टर बदलने को कहें।",
    "te": "వివరాల కోసం ఒక ఉత్పత్తిని నొక్కండి. లేదా పోల్చమని, "
          "చౌక ఎంపికలు చూపమని, ఫిల్టర్ మార్చమని చెప్పండి.",
    "hinglish": "Details ke liye kisi product par tap karein. Ya compare, "
                "cheaper options, ya filter change karne ko kahein.",
}

MAX_BULLETS = 5
MAX_SENTENCE_WORDS = 22

# Words/phrases that must never reach the user in chat text. Tests scan
# every generated example against this list.
JARGON_BLOCKLIST = (
    "historical dataset", "dataset-backed", "recorded catalog",
    "catalog records", "documented attributes", "documented match",
    "evidence-based", "value proxy", "rating reliability",
    "specification unknown", "minimum not established", "implausible",
    "shortlist", "retrieved catalog", "permitted individual",
    "insufficient evidence", "authorized feed", "blocked_by_authorization",
    "historical_catalog", "guardrail", "score_breakdown", "facets",
    "criteria", "validated catalog", "exact sku", "embeddings",
    "concatenated", "sentiment prevalence", "authenticity verdict",
    "cue counts", "binding constraints", "mandatory filters",
    "snapshot price", "price_kind", "product_id", "use-case weighting",
    "benchmarks", "reranked", "personal ranking",
    "consented memory", "memory consent", "exact documented",
)

# Ordered plain replacements for text produced elsewhere (review notes,
# evidence messages, model answers). Longest/most specific first.
_REPLACEMENTS = [
    (r"historical dataset prices?", "old saved (historical) price"),
    (r"historical catalog prices?", "old saved (historical) price"),
    (r"historical catalog", "old saved list"),
    (r"recorded catalog", "saved list"),
    (r"retrieved catalog", "saved list"),
    (r"catalog records?", "saved products"),
    (r"catalog matches", "matches"),
    (r"catalog products?", "products"),
    (r"in (?:our|the) catalog", "in my saved list"),
    (r"from (?:our|the) catalog", "from my saved list"),
    (r"recorded source specifications?", "saved details"),
    (r"recorded specifications?", "saved details"),
    (r"documented specifications?", "saved details"),
    (r"documented attributes?", "saved details"),
    (r"recorded filters?", "your choices"),
    (r"recorded price", "saved price"),
    (r"recorded rating", "saved rating"),
    (r"recorded match", "match"),
    (r"documented match", "match"),
    (r"evidence-based", "best"),
    (r"value-for-money winner", "best-value pick"),
    (r"value proxy", "value check"),
    (r"rating reliability is limited", "the rating may not be reliable"),
    (r"specifications?", "details"),
    (r"attributes?", "details"),
    (r"shortlist", "list"),
    (r"implausible", "looks wrong"),
    (r"unavailable", "not available"),
    (r"cannot be established", "cannot be confirmed"),
    (r"not established", "not confirmed"),
    (r"insufficient (?:review )?evidence", "not enough reviews"),
    (r"permitted individual reviews?", "reviews I can use"),
    (r"authorized live (?:retailer )?feed", "live shop connection"),
    (r"authorized feed", "live shop connection"),
    (r"retailer page", "shop page"),
    (r"retailers?", "shops"),
    (r"dataset", "saved list"),
    (r"recorded", "saved"),
    (r"documented", "saved"),
    (r"historical", "old saved (historical)"),
]
_REPLACEMENT_RES = [(re.compile(r"\b" + p + r"\b", re.I), r)
                    for p, r in _REPLACEMENTS]

_RAW_ID = re.compile(r"\b(?:[0-9a-f]{24}|[0-9a-f]{8}-[0-9a-f-]{27,})\b", re.I)
_SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


def _lang(lang):
    return lang if lang in LANGS else "en"


def spec_label(key):
    """Readable name for a stored spec key. Never returns a raw key."""
    k = str(key or "").strip().casefold()
    labels = {
        "ram_gb": "RAM", "ram": "RAM", "storage_gb": "Storage",
        "min_storage_gb": "Storage", "storage": "Storage",
        "battery_mah": "Battery", "battery": "Battery",
        "battery_info": "Battery", "battery_life_h": "Battery life",
        "screen_inches": "Screen size", "display": "Screen",
        "display_type": "Screen type", "resolution": "Screen clarity",
        "refresh_rate_hz": "Refresh rate", "processor": "Processor",
        "cpu_name": "Processor", "chipset": "Processor",
        "gpu_name": "Graphics", "graphics_card": "Graphics",
        "weight_kg": "Weight", "camera": "Camera",
        "rear_camera_mp": "Rear camera", "front_camera_mp": "Front camera",
        "charging_w": "Charging", "charging_speed": "Charging",
        "network": "Network", "sim": "SIM", "connectivity": "Connection",
        "connection_type": "Connection",
        "noise_cancellation": "Noise cancellation",
        "operating_system": "Operating system", "os": "Operating system",
        "colour": "Colour", "color": "Colour", "size": "Size",
        "size_system": "Size type", "material": "Material",
        "pattern": "Pattern", "gender": "For", "fit": "Fit",
        "neck_type": "Neck type", "sleeve_type": "Sleeve",
        "occasion": "Occasion", "watch_type": "Watch type",
        "skin_type": "Skin type", "pack_size": "Pack size",
        "capacity_l": "Capacity", "net_weight_g": "Net weight",
        "quantity_ml": "Quantity", "catalog_category": "Category",
        "product_type": "Type", "brand": "Brand", "model": "Model",
        "warranty": "Warranty", "ports": "Ports",
        "upgradeability": "Can upgrade", "software_support": "Software updates",
        "smart_tv": "Smart TV", "storage_type": "Storage type",
        "use_case": "Good for", "price": "Price", "rating": "Rating",
        "review_count": "Number of reviews",
    }
    if k in labels:
        return labels[k]
    words = [w for w in re.split(r"[_\s]+", k) if w and w not in ("gb", "mah")]
    return " ".join(w.upper() if w in ("ram", "cpu", "gpu", "usb", "tv")
                    else w.capitalize() for w in words) or "Detail"


_UNITS = {"ram_gb": "GB", "storage_gb": "GB", "min_storage_gb": "GB",
          "battery_mah": "mAh", "screen_inches": "inch",
          "refresh_rate_hz": "Hz", "weight_kg": "kg",
          "rear_camera_mp": "MP", "front_camera_mp": "MP",
          "charging_w": "W", "battery_life_h": "hours",
          "capacity_l": "litres", "net_weight_g": "g",
          "quantity_ml": "ml"}


def spec_value(key, value):
    """Readable spec value with its unit, when the unit is known."""
    text = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
    if not text or text.casefold() in ("unknown", "not recorded", "none",
                                       "null", "n/a", "-"):
        return ""
    unit = _UNITS.get(str(key or "").casefold())
    if unit and re.fullmatch(r"\d[\d,]*(?:\.\d+)?", text):
        number = float(text.replace(",", ""))
        shown = f"{number:,.0f}" if number == int(number) else f"{number:g}"
        return f"{shown} {unit}"
    return text


_SKIP_SPEC_KEYS = {"id", "product_id", "sku", "dataset", "source",
                   "source_url", "product_url", "image", "images",
                   "fingerprint", "external_id", "snapshot", "license",
                   "price_kind", "currency", "category"}


def readable_specs(specs, limit=4):
    """At most ``limit`` short 'Label: value' lines. No raw keys/IDs."""
    out, seen = [], set()
    if not isinstance(specs, dict):
        return out
    # Useful details first, in a stable, familiar order.
    order = ["ram_gb", "storage_gb", "processor", "cpu_name", "battery_mah",
             "screen_inches", "display_type", "refresh_rate_hz", "camera",
             "rear_camera_mp", "network", "colour", "color", "size",
             "material", "weight_kg", "connectivity", "noise_cancellation"]
    keys = [k for k in order if k in specs] + \
           [k for k in specs if k not in order]
    for key in keys:
        if str(key).casefold() in _SKIP_SPEC_KEYS:
            continue
        label, value = spec_label(key), spec_value(key, specs.get(key))
        if not value or label in seen or _RAW_ID.search(value):
            continue
        if len(value) > 60:
            value = value[:57].rstrip() + "…"
        seen.add(label)
        out.append(f"{label}: {value}")
        if len(out) >= limit:
            break
    return out


def plainify(text):
    """Re-word one piece of generated text into plain words.

    Removes raw IDs and snake_case keys, swaps jargon for everyday
    words, and breaks semicolon chains into short sentences. Facts,
    numbers and product names are left alone.
    """
    out = str(text or "")
    out = _RAW_ID.sub("", out)
    for pattern, replacement in _REPLACEMENT_RES:
        out = pattern.sub(replacement, out)
    out = _SNAKE.sub(lambda m: spec_label(m.group(0)), out)
    out = out.replace("; ", ". ")
    out = re.sub(r"\s+([.,!?])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    # Capitalise the first letter of each sentence again after swaps.
    out = re.sub(r"(^|[.!?]\s+|\n)([a-z])",
                 lambda m: m.group(1) + m.group(2).upper(), out)
    return out.strip()


def bullets(items, limit=MAX_BULLETS):
    """Short bullet lines, capped. Empty/duplicate lines dropped."""
    out = []
    for item in items or []:
        line = plainify(item).strip(" .")
        if line and line not in out:
            out.append("• " + line + ("" if line.endswith(("?", "…", "."))
                                      else "."))
        if len(out) >= limit:
            break
    return out


def structure(found=None, why=None, price_note=True, next_step=None,
              lang="en", verdict=None):
    """The standard product-answer shape.

    Only sections with something to say are shown. ``found``/``why`` may
    be a string or a list (rendered as at most MAX_BULLETS bullets).
    """
    lang = _lang(lang)
    head = HEADINGS[lang]
    parts = []

    def add(title, body):
        if body is None or body == "" or body == []:
            return
        if isinstance(body, (list, tuple)):
            lines = bullets(body)
            if lines:
                parts.append(f"{title}:\n" + "\n".join(lines))
        else:
            parts.append(f"{title}: {plainify(body)}")

    add(head["found"], found)
    add(head["why"], why)
    add(head["verdict"], verdict)
    if price_note:
        note = PRICE_NOTE[lang] if price_note is True else plainify(price_note)
        parts.append(f"{head['price']}: {note}")
    if next_step:
        step = NEXT_STEP[lang] if next_step is True else plainify(next_step)
        parts.append(f"{head['next']}: {step}")
    return "\n\n".join(parts)


def one_question(question, lang="en"):
    """A clarification is exactly one short question. Nothing else."""
    text = plainify(question)
    # Keep only the first question if a caller built two.
    match = re.search(r"^[^?]*\?", text)
    return (match.group(0) if match else text).strip()


def sentences(text):
    """Sentences/lines of a message, for readability checks."""
    out = []
    for line in str(text or "").splitlines():
        line = line.strip(" •")
        if not line:
            continue
        # A heading prefix ("Why: ...") is not part of the sentence.
        line = re.sub(r"^[^:]{2,30}:\s+", "", line)
        for part in re.split(r"(?<=[.!?।])\s+", line):
            part = part.strip()
            if part:
                out.append(part)
    return out


def readability_issues(text, max_words=MAX_SENTENCE_WORDS):
    """Problems a user would feel: long sentences, jargon, raw keys/IDs,
    too many bullets, dense paragraphs."""
    issues = []
    raw = str(text or "")
    low = raw.casefold()
    for term in JARGON_BLOCKLIST:
        if term in low:
            issues.append(f"jargon: {term}")
    if _SNAKE.search(raw):
        issues.append("raw key: " + _SNAKE.search(raw).group(0))
    if _RAW_ID.search(raw):
        issues.append("raw id")
    if raw.count("•") > MAX_BULLETS + 2:
        issues.append("too many bullets")
    for sentence in sentences(raw):
        words = len(sentence.split())
        if words > max_words:
            issues.append(f"long sentence ({words} words): {sentence[:80]}")
    for para in raw.split("\n\n"):
        if len(para) > 420 and "•" not in para:
            issues.append("dense paragraph")
    return issues
