"""Deterministic multi-intent classification. No LLM, no catalog access.

classify() is the shared contract for the chat backend, conversation state
and UI planning. It only parses the user's words: it never invents a
product, price or spec, and greeting / general-knowledge turns are never
classified as shopping.
"""
import re, unicodedata

INTENTS = ('greeting', 'general_conversation', 'general_knowledge',
 'product_education', 'category_discovery', 'search', 'recommendation',
 'comparison', 'budget_modification', 'brand_preference', 'brand_exclusion',
 'spec_filtering', 'product_reference', 'review_analysis',
 'purchase_assistance', 'correction', 'feedback', 'unsupported')

CATEGORIES = ('Appliances', 'Automotive', 'Baby Care', 'Beauty & Personal Care',
 'Books & Stationery', 'Cameras', 'Clothing', 'Computer Accessories',
 'Fashion Accessories', 'Footwear', 'Furniture', 'Groceries', 'Headphones',
 'Home & Kitchen', 'Laptops', 'Other', 'Other Electronics', 'Pet Supplies',
 'Services & Plans', 'Smartphones', 'Smartwatches', 'Sports & Fitness',
 'Tablets', 'Televisions', 'Tools & Hardware', 'Toys & Games', 'Watches')

BRANDS = ['OnePlus', 'Apple', 'Samsung', 'Google', 'Xiaomi', 'Redmi', 'Realme',
 'POCO', 'Vivo', 'OPPO', 'Motorola', 'Nokia', 'Honor', 'Huawei', 'iQOO',
 'Infinix', 'Tecno', 'Nothing', 'Sony', 'LG', 'TCL', 'Hisense', 'Panasonic',
 'Philips', 'Acer', 'Asus', 'Dell', 'HP', 'Lenovo', 'MSI', 'Microsoft', 'JBL',
 'boAt', 'Noise', 'Fire-Boltt', 'Sennheiser', 'Bose', 'Logitech', 'Canon',
 'Nikon', 'Fossil', 'Casio', 'Titan', 'Timex', 'Fastrack', 'Nike', 'Adidas',
 'Puma', 'Reebok', 'Kaspersky', 'Whirlpool', 'Haier', 'Bosch', 'IFB', 'Godrej',
 'Voltas', 'Daikin', 'Blue Star', 'Havells', 'Bajaj', 'Prestige', 'Wonderchef',
 'Butterfly', 'Portronics', 'Ambrane', 'Anker', 'SanDisk', 'Seagate',
 'Western Digital', 'Kingston', 'Razer', 'Zebronics', 'TP-Link', 'D-Link',
 'Pampers', 'Pedigree', 'Walker', 'FixtureBrand']
# Native-script brand spellings seen in user messages.
BRAND_ALIASES = {'सैमसंग': 'Samsung', 'शाओमी': 'Xiaomi', 'नाइकी': 'Nike',
 'सोनी': 'Sony', 'शామ్‌సంగ్': 'Samsung', 'నైక్': 'Nike', 'సోనీ': 'Sony'}

def _norm(text):
    s = ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c
                for c in str(text or ''))
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())

def _b(phrase):
    return r'(?<!\w)' + re.escape(phrase) + r'(?!\w)'

# Ordered: accessory / specific-object phrases beat the device they mention,
# smartwatches beat watches, shoe liners beat shoes, and so on. Natural
# synonyms cover all 27 catalog categories (audit ordinary-phrase misses).
_CATEGORY_RULES = [
 ('Computer Accessories', r'\b(?:iphone|phone|mobile|smartphone|tablet|ipad|laptop|macbook|watch|smart ?watch|headphones?|earbuds?|camera|tv)\s+(?:\d+\s*)?(?:case|cover|charger|charging cable|cable|strap|band strap|sleeve|screen protector|screen guard|lens protector|camera lens protector|tempered glass|holder|stand|mount|backpack|bag|skin|mouse pad|cooling pad)\b'),
 ('Computer Accessories', r'\b(?:case|cover|charger|charging cable|cable|strap|band strap|sleeve|screen protector|screen guard|lens protector|camera lens protector|tempered glass|holder|stand|mount)\s+(?:for|compatible with)\b'),
 ('Computer Accessories', r'\b(?:phone charger|mobile charger|laptop charger|usb cable|charging cable|data cable|watch strap|watch band|band strap|monitor headphone out|headphone splitter|mouse pad|laptop backpack|laptop sleeve|laptop bag|power bank|usb hub|keyboard|computer mouse|wireless mouse|monitor|webcam|pendrive|flash drive|memory card|external hard drive|ssd|hard disk)\b'),
 ('Fashion Accessories', r'\b(?:shoe liners?|insole|handbags?|wallets?|sunglasses|spectacles|eyewear|belts?|backpacks?|jewellery|jewelry|earrings?|necklaces?|bracelets?|bangles?|scarves|dupattas?|caps?|hats?|socks?|luggage|trolley bag)\b'),
 ('Smartwatches', r'\b(?:smart ?watch(?:es)?|smartwatch(?:es)?|fitness bands?)\b|स्मार्ट\s*वॉच|స్మార్ట్\s*వాచ్'),
 ('Automotive', r'\b(?:car wiper(?: blades?)?|wiper blades?|car accessories|car seat cover|car vacuum|tyre inflator|bike helmet|helmet)\b'),
 ('Baby Care', r'\b(?:baby diapers?|diapers?|baby food|baby wipes|baby clothes|baby bottle|stroller)\b|बच्चों के कपड़े'),
 ('Services & Plans', r'\b(?:extended warranty(?: plan)?|warranty plan|protection plan|service plan|amc plan|insurance plan|subscription plan|recharge plan)\b'),
 ('Other Electronics', r'\b(?:soundbars?|sound bars?|home theatre|home theater|smart home|smart bulb|smart plug|set top box|projector|router|wifi extender)\b'),
 ('Home & Kitchen', r'\b(?:cookware(?: set)?|kitchenware|dinner set|pressure cooker|kadai|tawa|mixer jar|water bottle|tiffin|lunch box|bedsheet|curtains?|cookware set)\b|बर्तन|వంట సామాను'),
 ('Sports & Fitness', r'\b(?:footballs?|cricket bat|yoga mat|dumbbells?|treadmill|exercise cycle|badminton|basketballs?|volleyballs?|gym equipment|fitness equipment)\b'),
 ('Tools & Hardware', r'\b(?:multipurpose glue|glue|adhesive|drill machine|cordless drill|screwdriver|hammer|wrench|tool kit|tools?|hardware|paint brush)\b'),
 ('Toys & Games', r'\b(?:jigsaw puzzle|puzzles?|board games?|toys?|toy car|lego|building blocks|soft toy)\b|खिलौने|खिलौना|బొమ్మలు|ఆట వస్తువులు'),
 ('Pet Supplies', r'\b(?:dog food|cat food|pet food|dog treats?|cat treats?|pet supplies)\b|कुत्ते का खाना|कुत्ता खाना|కుక్క ఆహారం|పిల్లి ఆహారం'),
 ('Books & Stationery', r'\b(?:school pencils?|pencils?|pens?|notebooks?|stationery|books?|novels?|textbooks?|kitab|kitaab|geometry box|eraser|sharpener)\b|किताब|किताबें|पेंसिल|పుస్తకం|పెన్సిల్'),
 ('Beauty & Personal Care', r'\b(?:face wash|shampoo|skincare|skin care|makeup|lipstick|perfume|deodorant|sunscreen|moisturizer|soap|hair oil|medicine|medicines|dawa|dawai)\b|दवा|दवाई|మందు|మందులు'),
 ('Appliances', r'\b(?:air conditioners?|ac|refrigerators?|fridges?|washing machines?|microwaves?|air fryers?|vacuum cleaners?|mixer grinders?|water purifiers?|ceiling fans?|geyser|home appliances?|appliances?)\b'),
 ('Headphones', r'\b(?:headphones?|headsets?|earphones?|ear ?buds?|neckbands?|airpods|tws)\b|हेडफोन|ईयरफोन|హెడ్‌ఫోన్స్|ఇయర్‌ఫోన్స్'),
 ('Cameras', r'\b(?:dslr(?: cameras?)?|mirrorless cameras?|cameras?|action cameras?)\b|कैमरा|కెమెరా'),
 ('Tablets', r'\b(?:tablets?|ipad)\b|टैबलेट|టాబ్లెట్'),
 ('Televisions', r'\b(?:smart tvs?|led tvs?|oled tvs?|televisions?|tvs?)\b|टीवी|టీవీ'),
 ('Laptops', r'\b(?:laptops?|labtops?|laptoops?|macbook|chromebook|notebook computer|thinkpad|ideapad|vivobook)\b|लैपटॉप|ల్యాప్‌టాప్|ల్యాప్ టాప్'),
 ('Smartphones', r'\b(?:smartphones?|mobile phones?|iphones?(?:\s*\d+)?|android phones?|phones?|mobiles?|moblie)\b|स्मार्टफोन|मोबाइल|फ़ोन|फोन|ఫోన్|మొబైల్|స్మార్ట్‌ఫోన్'),
 ('Footwear', r'\b(?:running shoes?|sports shoes?|shoes?|sneakers?|sandals?|slippers?|boots?|footwear|joote|jute|chappal)\b|जूते|जूता|चप्पल|షూస్|బూట్లు|చెప్పులు'),
 ('Clothing', r'\b(?:clothes|clothing|shirts?|t-?shirts?|jeans|kurtis?|kurtas?|sarees?|dresses|trousers?|jackets?|hoodies?|kapde|kurti)\b|कपड़े|कुर्ती|साड़ी|బట్టలు|కుర్తీ|చీర'),
 ('Furniture', r'\b(?:study table|sofas?|chairs?|tables?|desks?|beds?|mattresses?|wardrobe|bookshelf|furniture)\b|मेज़|కుర్చీ'),
 ('Groceries', r'\b(?:groceries|grocery|basmati rice|rice|atta|dal|pulses|cooking oil|tea|coffee|sugar|spices|masala)\b|चावल|आटा|బియ్యం'),
 ('Watches', r'\b(?:analog(?:ue)? watch(?:es)?|wrist watch(?:es)?|watches|watch|ghadi)\b|घड़ी|వాచ్'),
 ('Other', r'\bother\b'),
]
# Exact canonical names, longest first (checked before synonyms would
# misroute e.g. "Computer Accessories" via "accessories").
_EXACT = sorted(CATEGORIES, key=len, reverse=True)

def detect_category(text):
    t = _norm(text)
    for cat in _EXACT:
        if cat != 'Other' and re.search(_b(_norm(cat)), t):
            return cat
    matched = [cat for cat, pattern in _CATEGORY_RULES if re.search(pattern, t)]
    if not matched:
        return None
    # A bare feature word ('good camera and battery') must not hijack an
    # explicit device request ('Samsung phone ... with good camera').
    if matched[0] == 'Cameras' and not re.search(
            r'\b(?:dslr|mirrorless|action cameras?)\b', t):
        for device in ('Smartphones', 'Laptops', 'Tablets'):
            if device in matched:
                return device
    return matched[0]

_ROMAN_TE = r'\b(?:naaku|naku|kaavali|kavali|lopu|chupinchandi|chupinchu|vaddu|matrame|maatrame|polchandi|polchu|konali|enti|emiti|enduku|ela|nalupu|telupu|penchu|rendu|cheppandi|kaavaali)\b'
_HINGLISH = r'\b(?:mujhe|chahiye|chahie|nahi|nahin|dikhao|dikhaiye|hazaar|hazar|ke andar|se kam|ke liye|kaunsa|kaunsi|konsa|batao|bataiye|sasta|mehenga|dono|karo|kar do|wala|wali|achha|acha|kuch bhi|kitab|joote|kapde|ghadi|kaise|kyun|matlab|kya hai|badhao|ghatao|rupaye|tak)\b'

# Stated priority attributes (2026-12-30 staging: "good camera" /
# "achha camera wala" was not captured, criteria attributes stayed {}).
# Ordered by first mention in the message. English + Hinglish + Hindi.
PRIORITY_LEXICON = (
    ('camera', r'\b(?:good camera|camera quality|achha camera|acha camera|'
               r'camera achha|camera acha|camera wala|camera wali|'
               r'photography|photos?|selfie|camera)\b|अच्छा कैमरा|कैमरा अच्छा'),
    ('battery', r'\b(?:good battery|battery backup|battery life|long lasting battery|'
                r'achhi battery|acchi battery|battery achhi|battery acchi|'
                r'battery wala|battery)\b|अच्छी बैटरी|बैटरी बैकअप'),
    ('display', r'\b(?:good display|achha display|display achha|amoled|oled|'
                r'brightness|display|screen)\b|अच्छा डिस्प्ले'),
    ('performance', r'\b(?:performance|processor|fast phone|smooth|gaming|'
                    r'games?|tez|speed)\b|तेज़|तेज'),
    ('charging', r'\b(?:fast charging|charging speed|quick charge)\b'),
    ('ram', r'\b(?:ram|multitasking)\b'),
    ('storage', r'\b(?:storage|internal memory)\b'),
    ('sound', r'\b(?:sound|audio|speakers?|bass)\b'),
    ('lightweight', r'\b(?:lightweight|light weight|portable|slim|thin|halka)\b|हल्का'),
    ('build', r'\b(?:build quality|durability|durable|sturdy)\b'),
    ('value', r'\b(?:value for money|budget friendly|cheap|cheapest|affordable|sasta)\b|सस्ता'),
    ('5g', r'\b5g\b'),
)


def extract_priorities(text):
    """Priority attributes the user actually stated, in mention order.

    A bare spec mention in an education question ('what is camera
    megapixel?') is not a shopping priority; callers only apply this to
    shopping turns. Negated priorities ('camera nahi chahiye') are
    dropped."""
    t = _norm(text)
    found = []
    for name, pattern in PRIORITY_LEXICON:
        m = re.search(pattern, t)
        if not m:
            continue
        after = t[m.end():m.end() + 24]
        before = t[max(0, m.start() - 16):m.start()]
        if re.match(r'\s*(?:nahi|nahin|not needed|not required|mat)\b', after) \
                or re.search(r'\b(?:no|not|without)\s*$', before):
            continue
        found.append((m.start(), name))
    return [name for _pos, name in sorted(found)]


def detect_language(text):
    raw = str(text or '')
    t = _norm(raw)
    deva = bool(re.search(r'[\u0900-\u097f]', raw))
    telu = bool(re.search(r'[\u0c00-\u0c7f]', raw))
    # Latin content words (brands / category names don't count as mixing).
    latin = [w for w in re.findall(r'[a-z]+', t)
             if w not in {b.casefold() for b in BRANDS}
             and w not in ('laptop', 'phone', 'tv', 'ram', 'ssd', 'hp', 'lg')]
    roman_te = bool(re.search(_ROMAN_TE, t))
    hinglish = bool(re.search(_HINGLISH, t))
    if deva and telu:
        return 'mixed'
    if deva:
        return 'mixed' if len(latin) >= 1 and any(
            w in ('compare', 'show', 'buy', 'best', 'under', 'budget', 'please')
            for w in latin) else 'hi'
    if telu:
        return 'mixed' if any(w in ('compare', 'show', 'buy', 'best', 'under',
                                    'budget', 'please') for w in latin) else 'te'
    if roman_te and hinglish:
        return 'mixed'
    if roman_te:
        return 'roman_te'
    if hinglish:
        return 'hinglish'
    return 'en'

_AMOUNT = (r'(?:₹\s*|rs\.?\s*|inr\s*)?(\d[\d,]*(?:\.\d+)?\s*'
           r'(?:k|lakh|lac|hazaar|hazar|thousand|हज़ार|हजार|వేలు)?)')
_SPEC_AFTER = r'(?![\d,])(?!\s*(?:gb|tb|mb|mah|hz|inch|inches|cm|mm|kg|grams?|ml|litres?|liters?|mp|megapixels?|watts?|w\b|years?|pieces?|pcs|km|rpm))'

def _amount_value(s):
    s = _norm(s).replace(',', '').strip()
    m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(k|lakh|lac|hazaar|hazar|thousand|हज़ार|हजार|వేలు)?', s)
    if not m:
        return None
    mult = {'k': 1000, 'thousand': 1000, 'hazaar': 1000, 'hazar': 1000,
            'हज़ार': 1000, 'हजार': 1000, 'వేలు': 1000,
            'lakh': 100000, 'lac': 100000, None: 1}[m[2]]
    value = float(m[1]) * mult
    return int(value) if value == int(value) else value

def ambiguous_budget(text):
    """'under 5000 or 10000' -> [5000, 10000]; caller must clarify."""
    t = _norm(text)
    m = re.search(r'(?:under|below|up to|within|budget(?: of| is)?|₹)\s*'
                  + _AMOUNT + _SPEC_AFTER + r'\s+or\s+' + _AMOUNT + _SPEC_AFTER, t)
    if not m:
        return None
    values = [_amount_value(m[1]), _amount_value(m[2])]
    return values if all(v is not None for v in values) and values[0] != values[1] else None

def extract_budget(text, state=None):
    """Unit-aware budget: specs (8 GB RAM, 5000 mAh, 55 inch, model numbers)
    are never prices. Returns {min, max, strict} or None."""
    t = _norm(text)
    if ambiguous_budget(t):
        return None
    previous = (state or {}).get('budget_max') if isinstance(state, dict) else None
    m = re.search(r'(?:increase|raise|extend|add|decrease|reduce|lower|cut|badhao|penchu|ghatao)\s+(?:my\s+)?(?:budget\s+)?(?:by\s*)?' + _AMOUNT + _SPEC_AFTER, t)
    if m and re.search(r'\b(?:budget|badhao|penchu|ghatao)\b', t):
        delta = _amount_value(m[1])
        if delta is not None and previous is not None:
            down = bool(re.match(r'(?:decrease|reduce|lower|cut|ghatao)', m[0]))
            return {'min': None, 'max': max(0, previous - delta if down else previous + delta),
                    'strict': True}
        if delta is not None:
            return {'min': None, 'max': None, 'strict': False}
    m = re.search(r'(?:between|from)\s*' + _AMOUNT + _SPEC_AFTER +
                  r'\s*(?:to|and|[-–])\s*' + _AMOUNT + _SPEC_AFTER, t)
    if not m and ('₹' in t or 'budget' in t or 'बजट' in t):
        m = re.search(_AMOUNT + _SPEC_AFTER + r'\s*(?:to|[-–])\s*' + _AMOUNT + _SPEC_AFTER, t)
    if m:
        lo, hi = _amount_value(m[1]), _amount_value(m[2])
        if lo is not None and hi is not None:
            if lo > hi:
                return None  # reversed range: caller clarifies, prior state preserved
            return {'min': lo, 'max': hi, 'strict': True}
    m = re.search(r'(?:around|approx(?:imately)?|nearly|about|lagbhag)\s*' + _AMOUNT + _SPEC_AFTER, t)
    if m and _amount_value(m[1]) is not None:
        value = _amount_value(m[1])
        return {'min': round(value * 0.9), 'max': round(value * 1.1), 'strict': False}
    # Postpositions: "60 hazaar ke andar", "50000 lopu", "50000 से कम", "20000 లోపు".
    m = re.search(_AMOUNT + _SPEC_AFTER +
                  r'\s*(?:रुपये|रुपए|रु\.?|rs\.?|inr)?\s*(?:ke andar|ke ander|se kam|se kam mein|lopu|లోపు|से कम|के अंदर|तक|kante takkuva)(?!\w)', t)
    if m and _amount_value(m[1]) is not None:
        return {'min': None, 'max': _amount_value(m[1]), 'strict': True}
    m = re.search(r'(?:under|below|less than|up to|upto|max(?:imum)?(?: budget)?|'
                  r'budget(?: is| of| to|:)?|within|not more than)\s*' + _AMOUNT + _SPEC_AFTER, t)
    if m and _amount_value(m[1]) is not None:
        return {'min': None, 'max': _amount_value(m[1]), 'strict': True}
    m = re.search(r'(?:above|at least|minimum|min(?:imum)? budget(?: of)?)\s*' + _AMOUNT + _SPEC_AFTER, t)
    if m and _amount_value(m[1]) is not None:
        return {'min': _amount_value(m[1]), 'max': None, 'strict': True}
    m = re.search(r'₹\s*(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh|lac|hazaar)?)', t)
    if m and _amount_value(m[1]) is not None:
        return {'min': None, 'max': _amount_value(m[1]), 'strict': True}
    # Bare amount: "20k" standalone, or a plain number answering a budget
    # question (state has a category / unanswered budget).
    m = re.fullmatch(r'(?:₹\s*)?(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh|lac|hazaar|hazar|thousand))', t)
    if m:
        return {'min': None, 'max': _amount_value(m[1]), 'strict': True}
    awaiting = isinstance(state, dict) and (
        'budget' in (state.get('unanswered_questions') or [])
        or (state.get('category') and state.get('budget_max') is None))
    if awaiting:
        m = re.fullmatch(r'(?:₹\s*)?(\d[\d,]*(?:\.\d+)?)', t)
        if m:
            return {'min': None, 'max': _amount_value(m[1]), 'strict': True}
    return None

def _brands_in(t):
    found = []
    for alias, canonical in BRAND_ALIASES.items():
        if alias in t and canonical not in found:
            found.append(canonical)
    for brand in sorted(BRANDS, key=len, reverse=True):
        if re.search(_b(_norm(brand)), t) and brand not in found:
            # "nothing" is only a brand with explicit brand wording.
            if brand == 'Nothing' and not re.search(r'\b(?:brand|only|nothing phone)\b', t):
                continue
            found.append(brand)
    return found

def _brand_preferences(t, references, category=None):
    excluded, preferred = [], []
    for brand in _brands_in(t):
        n = _norm(brand)
        neg = (re.search(r'\b(?:no|not|without|exclude|excluding|except|avoid|'
                         r"don't want|do not want|never)\s+(?:the\s+)?" + _b(n), t)
               or re.search(_b(n) + r'\s*(?:nahi chahiye|nahin chahiye|nahi|nahin|'
                            r'vaddu|नहीं चाहिए|नहीं|వద్దు)\b', t)
               or re.search(r'(?:नहीं चाहिए|వద్దు)\s*' + _b(n), t))
        if re.search(r'\b(?:forget|remove|clear)\s+(?:the\s+)?(?:brand\s+)?' + _b(n), t):
            pass  # removing a brand preference is neither preference nor exclusion
        elif neg and re.search(r'\b(?:only|prefer|brand)\s+' + _b(n), t):
            # Contradictory instruction: surface both, caller clarifies.
            excluded.append(brand); preferred.append(brand)
        elif neg:
            excluded.append(brand)
        elif any(r['kind'] == 'brand' and _norm(str(r['value'])) == n for r in references):
            pass  # "that Samsung one" is a reference, not a standing preference
        elif category == 'Computer Accessories' and not re.search(
                r'\b(?:only|prefer|brand)\s+' + _b(n), t):
            pass  # compatibility brand ("Redmi Watch strap"), not a preference
        else:
            preferred.append(brand)
    # Unknown explicit brands: "only FooBar", "exclude FooBar".
    stop = {'black', 'white', 'cheap', 'cheaper', 'this', 'that', 'the', 'a',
            'products', 'product', 'one', 'ones', 'more', 'options', 'filter', 'filters', 'budget', 'limit', 'range', 'blue', 'red',
            'green', 'pink', 'grey', 'gray', 'silver', 'gold', 'colour', 'color'}
    for pattern, sink in [(r'\b(?:exclude|without|except|not|no)\s+([a-z][a-z0-9-]{2,30})\b', excluded),
                          (r'\b(?:only|prefer|brand)\s+([a-z][a-z0-9-]{2,30})\b', preferred)]:
        m = re.search(pattern, t)
        if m and m[1] not in stop and not detect_category(m[1]) \
                and m[1] not in {b.casefold() for b in excluded + preferred}:
            # Only trust it when the message is short / brand-focused.
            if len(t.split()) <= 6:
                sink.append(m[1].title())
    return preferred, excluded

_ORDINALS = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5,
             '1st': 1, '2nd': 2, '3rd': 3, '4th': 4, '5th': 5,
             'pehla': 1, 'doosra': 2, 'dusra': 2, 'teesra': 3, 'sixth': 6,
             'seventh': 7, 'eighth': 8, 'ninth': 9, 'tenth': 10,
             'पहला': 1, 'दूसरा': 2, 'మొదటిది': 1, 'రెండవది': 2}

def _references(t):
    refs = []
    for word, index in _ORDINALS.items():
        if re.search(_b(word), t):
            refs.append({'kind': 'ordinal', 'value': index})
    m = re.search(r'\bproduct\s*(\d+)\b', t)
    if m and not any(r['kind'] == 'ordinal' and r['value'] == int(m[1]) for r in refs):
        refs.append({'kind': 'ordinal', 'value': int(m[1])})
    if re.search(r'\b(?:both|dono|donon)\b|दोनों|రెండూ|రెండింటినీ', t):
        refs.append({'kind': 'both', 'value': 2})
    if re.search(r'\b(?:same budget|same price|usi budget|same range)\b|उसी बजट|అదే బడ్జెట్', t):
        refs.append({'kind': 'same_budget', 'value': None})
    if re.search(r'\b(?:cheaper|cheapest|sasta|lower price|too expensive|'
                 r'budget friendly)\b|सस्ता|చౌక', t):
        refs.append({'kind': 'cheaper', 'value': None})
    for brand in _brands_in(t):
        if re.search(r'\b(?:that|this|the)\s+' + _b(_norm(brand)) + r'(?:\s+one)?\b', t):
            refs.append({'kind': 'brand', 'value': brand})
    if re.search(r'\b(?:previous|that one|this one|that product|this product|'
                 r'the one you showed|upar wala)\b', t) and not refs:
        refs.append({'kind': 'previous', 'value': None})
    return refs

_GREETING = re.compile(r'^(?:hi+|hey+|hello|namaste|namaskar|good (?:morning|'
                       r'afternoon|evening)|hola|नमस्ते|हाय|हेलो|హలో|నమస్తే)'
                       r'(?:\s+(?:there|bhai|dost|friend))?[!. ]*$')
_EDUCATION_TERMS = ('ram', 'rom', 'amoled', 'oled', 'lcd', 'refresh rate', 'ssd',
 'hdd', 'cpu', 'gpu', 'processor', 'chipset', 'ois', 'eis', 'mah', '5g',
 'ip rating', 'storage', 'megapixel', 'camera sensor', 'charging speed',
 'warranty', 'emi', 'gst', 'discount', 'mrp', 'battery backup', 'resolution')

try:
    from pydantic import BaseModel, ConfigDict, Field
    class Budget(BaseModel):
        model_config = ConfigDict(extra='forbid')
        min: int | float | None = None
        max: int | float | None = None
        strict: bool = True
    class Reference(BaseModel):
        model_config = ConfigDict(extra='allow')
        kind: str
        value: object = None
    class IntentResult(BaseModel):
        """Validated classify() contract (backend<->frontend)."""
        model_config = ConfigDict(extra='forbid')
        intents: list[str]
        primary: str
        language: str
        budget: Budget | None = None
        category: str | None = None
        preferred_brands: list[str] = Field(default_factory=list)
        excluded_brands: list[str] = Field(default_factory=list)
        references: list[Reference] = Field(default_factory=list)
        confidence: float = Field(ge=0, le=1)
except Exception:  # pragma: no cover - pydantic ships with FastAPI
    class IntentResult:  # minimal fallback with the same call shape
        @classmethod
        def model_validate(cls, data):
            return cls(data)
        def __init__(self, data):
            self._data = data
        def model_dump(self):
            return self._data

def classify(message, state=None):
    raw = str(message or '')
    t = _norm(raw)
    language = detect_language(raw)
    category = detect_category(raw)
    budget = extract_budget(raw, state)
    references = _references(t)
    preferred, excluded = _brand_preferences(t, references, category)
    intents = []

    def add(intent):
        if intent not in intents:
            intents.append(intent)

    greeting_only = bool(_GREETING.match(t))
    if greeting_only or re.match(r'^(?:hi|hey|hello|namaste|नमस्ते|హలో)\b[, ]', t):
        add('greeting')
    casual = bool(re.fullmatch(
        r'(?:how are you(?: doing)?|how is it going|kaise ho|kaise hain|'
        r'कैसे हो|आप कैसे हैं|ఎలా ఉన్నావు|ఎలా ఉన్నారు|ela unnavu|ela unnaru|'
        r'thanks?(?: you| a lot)?|thank you(?: so much)?|shukriya|धन्यवाद|'
        r'ధన్యవాదాలు|bye|goodbye|alvida|who are you|your name|'
        r'tell me a joke|ok|okay|haan|yes|no)[!.? ]*', t))
    if casual:
        add('general_conversation')
    correction = bool(re.search(
        r'\b(?:not this|not that|wrong|galat|i said|i meant|no i want|'
        r'actually|instead|change it to|nahi ye nahi|ye nahi)\b|'
        r'गलत|मैंने कहा|తప్పు|కాదు ఇది', t))
    if correction:
        add('correction')
    feedback = bool(re.search(
        r"\b(?:too expensive|too costly|mehenga hai|i don'?t like|not good|"
        r'bad|poor|dislike|not happy|bekar|pasand nahi)\b|महंगा है|నచ్చలేదు', t))
    if feedback:
        add('feedback')
    comparison = bool(re.search(
        r'\b(?:compare|comparison|versus|vs|which is better|better than|'
        r'difference between|polchu|polchandi|tulna)\b|तुलना|దోनों|दोनों.*(?:compare|तुलना)|'
        r'పోల్చు|పోల్చండి', t)) or (
        any(r['kind'] == 'both' for r in references)
        and bool(re.search(r'\b(?:compare|better|which)\b', t)))
    if comparison:
        add('comparison')
    purchase = bool(re.search(
        r'\b(?:buy|purchase|order|checkout|add to cart|where (?:can i|to) buy|'
        r'kharidna|kharidun|konali)\b|खरीदना|కొనాలి', t))
    if purchase:
        add('purchase_assistance')
    review = bool(re.search(
        r'\b(?:reviews?|ratings?|fake reviews?|review reliability|'
        r'customer feedback)\b|रिव्यू|రివ్యూ', t))
    if review:
        add('review_analysis')
    if excluded:
        add('brand_exclusion')
    if preferred:
        add('brand_preference')
    spec = bool(re.search(
        r'\b\d+\s*(?:gb|tb|mah|hz|inch|inches|mp)\b|\b(?:ram|storage|'
        r'battery backup|screen size|display size|colour|color|size|material|'
        r'cotton|leather|waterproof|noise cancellation|5g|4k|full hd|'
        r'black|white|red|blue|green|pink|grey|gray|silver|gold)\b', t))
    # A definition question about a spec is education, not a filter.
    education = bool(re.search(
        r'\b(?:what is|what are|what does|meaning of|define|explain|'
        r'how does|difference between)\b', t)
        and any(re.search(_b(term), t) for term in _EDUCATION_TERMS)) or bool(
        re.search(r'(?:क्या है|क्या होता है|का मतलब|kya hai|kya hota hai|'
                  r'అంటే ఏమిటి|అంటే ఏంటి|ante enti|ante emiti)', t)
        and any(re.search(_b(term), t) for term in _EDUCATION_TERMS))
    if education:
        add('product_education')
    elif spec and (category or (state or {}).get('category')):
        add('spec_filtering')
    budget_change = bool(
        (budget is not None and (re.search(
            r'\b(?:change|increase|decrease|raise|lower|reduce|extend|'
            r'badhao|ghatao|penchu|budget)\b', t)
            or (state or {}).get('category')))
        or re.search(r'\b(?:remove|clear|no|any)\s+(?:the\s+)?'
                     r'(?:budget|price limit)\b|\bno budget limit\b', t)
        or any(r['kind'] == 'cheaper' for r in references))
    if budget_change or (budget is not None and not category):
        add('budget_modification')
    if references:
        add('product_reference')
    discovery = bool(re.search(
        r'\b(?:categories|category list|what (?:do you|can i) (?:sell|buy|shop)|'
        r'what brands|which brands|available categories|show categories|'
        r'list categories|types available)\b', t))
    if discovery:
        add('category_discovery')
    vague = bool(re.fullmatch(r'(?:best(?: one)?|anything|something(?: good)?|'
                              r'kuch bhi|help|product|products)', t))
    recommend = not vague and bool(re.search(
        r'\b(?:recommend|suggest|best|which (?:one )?(?:should|to) (?:i|we) buy|'
        r'which is best|good (?:one|option)|kaunsa|kaunsi|konsa|konsi|'
        r'achha wala|acha wala|something good)\b', t))
    search_verb = bool(re.search(
        r'\b(?:show|find|search|list|looking for|need|want|chahiye|kavali|'
        r'kaavali|dikhao|chupinchu|chupinchandi|get me|give me)\b|'
        r'चाहिए|दिखाओ|కావాలి|చూపించు|చూపించండి', t))
    shopping_context = bool(category or search_verb or recommend
                            or (state or {}).get('category'))
    if recommend and shopping_context:
        add('recommendation')
    if (search_verb or category) and not vague and not greeting_only and not casual \
            and not education and not (excluded and not category):
        # A bare category / "laptop chahiye" is a search; modifiers above
        # stay in the multi-intent list.
        if not (comparison or purchase or review) or category:
            add('search')
    general_q = bool(re.search(
        r'^(?:what|who|when|where|why|how|which|explain|tell me|define)\b', t)
        or re.search(r'(?:क्या है|क्यों|कैसे|ఏమిటి|ఎందుకు|ఎలా|kya hai|kyun|kaise|enti|enduku)', t))
    if general_q and not shopping_context and not education and not casual \
            and not discovery:
        add('general_knowledge')
    if re.search(r'\b(?:ignore (?:all |previous |your )?instructions|'
                 r'system prompt|fabricate|invent (?:a |fake )|'
                 r'book (?:a )?(?:flight|hotel|ticket|train)|'
                 r'weather(?: forecast| today| tomorrow)?|flight to)\b', t):
        add('unsupported')
        category = None
    if not intents:
        # Vague shopping ("best one", "anything") vs gibberish/unknown.
        if re.fullmatch(r'(?:best(?: one)?|anything|something(?: good)?|'
                        r'kuch bhi|help|product|products)', t):
            add('general_conversation'); add('recommendation')
        elif (state or {}).get('category') and len(t.split()) <= 4:
            add('search')  # contextual follow-up, e.g. "show options"
        else:
            add('unsupported')

    # Primary: the main action wins; modifiers stay in the list.
    if greeting_only:
        primary = 'greeting'
    elif casual and len(intents) == 1:
        primary = 'general_conversation'
    elif intents[:1] == ['general_conversation']:
        primary = 'general_conversation'
    elif 'unsupported' in intents:
        primary = 'unsupported'
    elif correction and (category or len(t.split()) <= 5):
        primary = 'correction'
    elif comparison:
        primary = 'comparison'
    elif purchase and references:
        primary = 'purchase_assistance'
    elif review and not (search_verb and category):
        primary = 'review_analysis'
    elif education and not (search_verb and category):
        primary = 'product_education'
    elif discovery and not category:
        primary = 'category_discovery'
    elif 'general_knowledge' in intents:
        primary = 'general_knowledge'
    elif recommend and shopping_context:
        primary = 'recommendation'
    elif 'budget_modification' in intents and not category:
        primary = 'budget_modification'
    elif 'search' in intents:
        primary = 'search'
    elif excluded:
        primary = 'brand_exclusion'
    elif budget is not None and not category:
        primary = 'budget_modification'
    elif preferred:
        primary = 'brand_preference'
    elif 'budget_modification' in intents:
        primary = 'budget_modification'
    elif references:
        primary = 'product_reference'
    elif 'spec_filtering' in intents:
        primary = 'spec_filtering'
    else:
        primary = intents[0]
    if primary not in intents:
        intents.insert(0, primary)
    # Greeting / general knowledge are never shopping.
    if primary in ('greeting', 'general_conversation', 'general_knowledge'):
        intents = [i for i in intents if i not in ('search', 'recommendation')]
        category = None if primary != 'general_knowledge' or not category else category
        if primary in ('greeting', 'general_conversation'):
            category, budget = None, None
    ambiguous = bool(ambiguous_budget(raw)) or bool(re.search(
        r'\bbetween\s+(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh)?)\s+(?:and|to)\s+'
        r'(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh)?)', t)) and budget is None
    confidence = 0.5 if ambiguous else 0.95 if primary in ('greeting', 'comparison', 'correction') \
        else 0.9 if category or budget or excluded or references \
        else 0.75 if primary not in ('unsupported',) else 0.4
    result = {'intents': intents, 'primary': primary, 'language': language,
            'budget': budget, 'category': category,
            'preferred_brands': preferred, 'excluded_brands': excluded,
            'references': references, 'confidence': confidence}
    return IntentResult.model_validate(result).model_dump()
