"""Catalog search; never treats similar model numbers as exact matches."""
import difflib
import json
import re
from backend.catalog import adapt, transaction
from backend.retrieval import is_catalog_item

try:
    from rapidfuzz.fuzz import ratio as _ratio
except ImportError:
    def _ratio(a, b):
        return 100 * difflib.SequenceMatcher(None, a, b).ratio()

STOP = set("a an the show find me please want need buy looking for under budget catalog product products search in with".split())

def words(text):
    text=re.sub(r'(?i)(iphone|pixel)(\d+)',r'\1 \2',str(text))
    return re.findall(r"[^\W_]+", text.casefold(), re.UNICODE)

def tokens(text):
    return list(dict.fromkeys(t for t in words(text) if t not in STOP))[:12]

def equivalent(a, b):
    if a == b:
        return True
    if len(a) > 3 and (a.rstrip('s') == b.rstrip('s')):
        return True
    # Numeric/model identifiers may not be corrected into another model.
    if any(c.isdigit() for c in a + b):
        return False
    return len(a) >= 5 and abs(len(a)-len(b)) <= 2 and _ratio(a,b) >= 80

def model_phrase(terms, title):
    """Model numbers must occur as part of the requested model phrase."""
    if not any(any(ch.isdigit() for ch in t) for t in terms):
        return True
    for start in range(len(title)-len(terms)+1):
        if all(equivalent(a,b) for a,b in zip(terms,title[start:])):
            # A base iPhone model is not a Pro, Plus, Mini or e model.
            after=title[start+len(terms):]
            if terms[0] in ('iphone','iphon') and terms[-1].isdigit() and after and after[0] in ('pro','plus','mini','e'):
                continue
            # Compatibility mentions, even if token-contiguous, aren't the product.
            if any(t in ('for','compatible','fits') for t in title[max(0,start-3):start]):
                continue
            return True
    return False

def match_score(terms, record):
    title = words(record['name'])
    brand = words(record.get('brand',''))
    corpus = title + brand
    if not terms:
        return 0
    if not model_phrase(terms,title): return None
    score = 0
    for term in terms:
        if term in title: score += 12
        elif term in brand: score += 10
        elif any(equivalent(term,t) for t in corpus): score += 5
        else: return None
    if ' '.join(terms) in ' '.join(title): score += 8
    return score

QUERY_CATEGORY={'laptop':'Laptops','laptops':'Laptops','notebook':'Laptops','macbook':'Laptops','chromebook':'Laptops',
 'iphone':'Smartphones','phone':'Smartphones','phones':'Smartphones','smartphone':'Smartphones','smartphones':'Smartphones','mobile':'Smartphones',
 'tv':'Televisions','television':'Televisions','headphones':'Headphones','headphone':'Headphones','earbuds':'Headphones','earphones':'Headphones',
 'tablet':'Tablets','ipad':'Tablets','smartwatch':'Smartwatches','camera':'Cameras','shoes':'Footwear','shoe':'Footwear','sneakers':'Footwear'}
def relevance_key(terms, record, query=''):
    """Sort key: relevance/identity before price. A device query ranks real
    devices first and accessories last even when the accessory title matches
    every token and costs ₹78; an explicit accessory query is not demoted."""
    from backend.identity import accessory_evidence, implausible_price
    score = match_score(terms, record) or 0
    implied = next((QUERY_CATEGORY[t] for t in terms if t in QUERY_CATEGORY), None)
    category = record.get('category')
    identity = 0
    if implied and category == implied: identity += 40
    elif implied and category in ('Computer Accessories','Fashion Accessories'): identity -= 40
    query_is_accessory = bool(accessory_evidence(query)) if query else False
    accessory = 0 if query_is_accessory else (1 if accessory_evidence(record.get('name',''), None, record.get('product_type')) else 0)
    implausible = 1 if implausible_price(category, record.get('price'), record.get('currency','INR')) else 0
    rating = record.get('rating') or 0
    return (accessory, implausible, -(score + identity), -rating, record.get('price') or 0, record.get('id') or '')

def search_catalog(query='', category=None, budget=None, limit=40, *, exact=False):
    """Return only stored records; all meaningful query tokens must match.
    A bounded scan only happens when the SQL lexical candidate pool is empty or
    insufficient for a match. The search is independent of the chat/AI quota.
    """
    terms = tokens(query)
    # Infer only explicit common model-family categories; do not guess a number.
    if terms and equivalent(terms[0],'iphone'):
        terms[0]='iphone'
        if not category:category='Smartphones'
    elif terms and terms[0] in ('headphone','headphones','earbuds','earphones') and not category:
        category='Headphones'
    conditions, params = [], []
    if category:
        conditions.append('category=?'); params.append(category)
    if budget is not None:
        conditions.extend(['currency=?','price<=?']); params.extend(['INR',budget])
    base = 'SELECT payload FROM products'
    def scan(extra=None, args=(), cap=None):
        where = conditions + ([extra] if extra else [])
        sql = base + (' WHERE '+' AND '.join(where) if where else '') + ' ORDER BY price ASC,id ASC'
        values = params + list(args)
        if cap:
            sql += ' LIMIT ?'; values.append(cap)
        with transaction() as con:
            cursor = con.execute(adapt(sql), values)
            while batch := cursor.fetchmany(512):
                for row in batch:
                    yield json.loads(row[0])
    def collect(rows):
        results = []
        for record in rows:
            if not is_catalog_item(record): continue
            score = match_score(terms, record)
            if score is None: continue
            if exact and terms and not all(t in words(record['name'])+words(record.get('brand','')) for t in terms):
                continue
            results.append((score,record))
        return results
    if terms:
        # Exact title/name matches come first; LIKE only generates candidates.
        found = collect(scan('('+' AND '.join('lower(name) LIKE ?' for _ in terms)+')',
                             ['%'+t+'%' for t in terms], cap=8000))
        if not found and not exact:
            found = collect(scan(cap=50000))
    else:
        found = collect(scan(cap=5000))
    found.sort(key=lambda pair: relevance_key(terms, pair[1], query))
    seen, result = set(), []
    for _, record in found:
        key = (' '.join(words(record['name'])), record['currency'], record['price'])
        if key in seen: continue
        seen.add(key); result.append(record)
        if len(result) >= limit: break
    return result
