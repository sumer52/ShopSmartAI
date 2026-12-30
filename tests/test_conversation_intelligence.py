"""Conversation-intelligence suite (stream c, 2026-12-30).

Counting method: every intent case, category-identity case, chat turn,
UI-plan case and product-validation case in
``conversation_intelligence_cases.json`` is one test case with an
independent expected outcome, run as a unittest subTest. The corpus holds
>150 such cases, >100 multi-turn conversations and 27 category journeys
(exact counts are asserted in CorpusShapeTests and printed by
scripts/conversation_metrics.py).

New contract modules (backend.intent / conversation_state / ui_plan /
category_schemas) are imported guardedly: while a module is absent its
contract tests skip with an explicit reason instead of failing collection,
and the equivalent behaviour is still measured through the existing
shopping_chat / taxonomy.classify paths. No live API/Groq call is made:
GROQ_API_KEY is blanked and all data is local fixtures in a temp SQLite DB.
Mobile/desktop rendering is covered by the frontend stream; here every
chat response's ui_plan (when present) is validated server-side, which is
the part this suite can honestly verify.
"""
import importlib, json, os, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
CORPUS = json.loads((ROOT / 'tests' / 'conversation_intelligence_cases.json').read_text())
FIXTURES = CORPUS['fixtures']
FIXTURE_IDS = {f"{f['n']:024x}" for f in FIXTURES}
BUDGET_QUESTION = re.compile(
    r'what is your (?:preferred |total )?budget|बजट कितना|బడ్జెట్ ఎంత|budget kitna|'
    r'preferred budget for', re.I)
INTENT_VOCAB = {'greeting', 'general_conversation', 'general_knowledge', 'product_education',
    'category_discovery', 'search', 'recommendation', 'comparison', 'budget_modification',
    'brand_preference', 'brand_exclusion', 'spec_filtering', 'product_reference',
    'review_analysis', 'purchase_assistance', 'correction', 'feedback', 'unsupported'}
COMPONENT_TYPES = {'text', 'markdown', 'product_cards', 'budget_slider', 'category_selector',
    'filter_chips', 'quick_replies', 'comparison_table', 'spec_table', 'review_summary',
    'clarification', 'empty_state', 'error_state', 'purchase_links'}


def _optional(name):
    try:
        return importlib.import_module(name), None
    except Exception as exc:  # absent or broken: report, don't crash collection
        return None, f'{name} unavailable: {type(exc).__name__}: {exc}'


intent_mod, INTENT_ERR = _optional('backend.intent')
state_mod, STATE_ERR = _optional('backend.conversation_state')
ui_mod, UI_ERR = _optional('backend.ui_plan')
schema_mod, SCHEMA_ERR = _optional('backend.category_schemas')
MISSING_MODULES = [e for e in (INTENT_ERR, STATE_ERR, UI_ERR, SCHEMA_ERR) if e]


def fixture_rows():
    return [dict(id=f"{f['n']:024x}", name=f['name'], category=f['category'], brand=f['brand'],
                 price=f['price'], currency='INR', specs=f.get('specs') or {},
                 source='https://www.kaggle.com/datasets/example/fixture', license='CC0',
                 snapshot='2025', product_url='', rating=f.get('rating'),
                 review_count=f.get('review_count')) for f in FIXTURES]


def setup_fixture_db():
    """Temp SQLite DB + corpus fixtures. Returns (tmpdir, env_patch). Caller cleans up."""
    tmp = tempfile.TemporaryDirectory()
    env = patch.dict(os.environ, {'DATABASE_URL': '', 'SQLITE_FILE': tmp.name + '/db.sqlite',
                                  'GROQ_API_KEY': ''})
    env.start()
    from backend.catalog import ingest
    from backend import master
    ingest(fixture_rows())
    master.migrate()
    return tmp, env


def check_turn(resp, expect):
    """Return list of failure strings for one chat response vs independent expectation.
    Also enforces global invariants: fabricated ids, strict price cap, brand
    exclusion, repeated budget question, ui_plan validity (when present)."""
    fails = []
    products = resp.get('products') or []
    comp = (resp.get('comparison') or {}).get('products') or []
    for p in products + comp:
        if p.get('id') not in FIXTURE_IDS:
            fails.append(f"fabricated product id {p.get('id')!r} ({p.get('name')!r})")
    text = resp.get('text') or ''
    prefs = resp.get('preferences') or {}
    if 'products_min' in expect and len(products) < expect['products_min']:
        fails.append(f"expected >={expect['products_min']} products, got {len(products)}: {text[:120]!r}")
    if 'products_max' in expect and len(products) > expect['products_max']:
        fails.append(f"expected <={expect['products_max']} products, got {[p['name'] for p in products]}")
    if 'category' in expect:
        bad = [p['name'] for p in products if p.get('category') != expect['category']]
        if bad or not products:
            fails.append(f"expected all products in {expect['category']}, got "
                         f"{[(p['name'], p.get('category')) for p in products]}")
    if 'category_if_products' in expect:
        bad = [p['name'] for p in products if p.get('category') != expect['category_if_products']]
        if bad:
            fails.append(f"cross-category leakage into {expect['category_if_products']}: {bad}")
    if 'max_price' in expect:
        over = [(p['name'], p['price']) for p in products if p['price'] > expect['max_price']]
        if over:
            fails.append(f"strict budget violation >{expect['max_price']}: {over}")
    if 'min_price' in expect:
        under = [(p['name'], p['price']) for p in products if p['price'] < expect['min_price']]
        if under:
            fails.append(f"below range minimum {expect['min_price']}: {under}")
    if 'brand_only' in expect and products:
        bad = [p['name'] for p in products if (p.get('brand') or '').casefold() != expect['brand_only'].casefold()]
        if bad:
            fails.append(f"brand preference {expect['brand_only']} violated by {bad}")
    for brand in expect.get('brand_not', []):
        bad = [p['name'] for p in products if (p.get('brand') or '').casefold() == brand.casefold()]
        if bad:
            fails.append(f"brand exclusion {brand} violated by {bad}")
    for frag in expect.get('name_not_contains', []):
        bad = [p['name'] for p in products if frag.casefold() in p['name'].casefold()]
        if bad:
            fails.append(f"accessory/wrong product leaked ({frag!r}): {bad}")
    if expect.get('no_slider') and resp.get('budget_slider'):
        fails.append('budget slider shown on a non-shopping turn')
    if expect.get('slider') and not resp.get('budget_slider'):
        fails.append('expected budget slider / budget clarification')
    if 'comparison_min' in expect and len(comp) < expect['comparison_min']:
        fails.append(f"expected comparison of >={expect['comparison_min']}, got {len(comp)}: {text[:120]!r}")
    if expect.get('clarification'):
        if products:
            fails.append(f"ambiguous turn silently searched: {[p['name'] for p in products]}")
        if not (resp.get('choices') or '?' in text or resp.get('intent') == 'clarify'):
            fails.append(f"ambiguous turn gave no clarification: {text[:120]!r}")
    if expect.get('no_budget_question') and BUDGET_QUESTION.search(text):
        fails.append(f"repeated budget question after budget was answered: {text[:120]!r}")
    if 'language' in expect and resp.get('language') != expect['language']:
        fails.append(f"language {resp.get('language')!r} != {expect['language']!r}")
    if 'budget_pref' in expect and prefs.get('budget') != expect['budget_pref']:
        fails.append(f"preferences.budget {prefs.get('budget')!r} != {expect['budget_pref']!r}")
    if 'budget_pref_not' in expect and prefs.get('budget') == expect['budget_pref_not']:
        fails.append(f"spec value mistaken for budget: preferences.budget == {expect['budget_pref_not']}")
    if 'category_pref' in expect and prefs.get('category') != expect['category_pref']:
        fails.append(f"preferences.category {prefs.get('category')!r} != {expect['category_pref']!r}")
    for frag in expect.get('text_not_contains', []):
        if frag.casefold() in text.casefold():
            fails.append(f"text must not contain {frag!r}: {text[:160]!r}")
    if 'text_contains_any' in expect and not any(
            frag.casefold() in text.casefold() for frag in expect['text_contains_any']):
        fails.append(f"text contains none of {expect['text_contains_any']}: {text[:160]!r}")
    if expect.get('best_pick_present'):
        blob = (text + ' ' + str(resp.get('conclusion') or '')).casefold()
        if not (resp.get('best_picks') or resp.get('best_overall') or resp.get('best_value')
                or 'best' in blob or 'value' in blob or 'first in' in blob
                or 'lowest recorded' in blob):
            fails.append(f'no best overall/value pick identified: {text[:140]!r}')
    if 'intent_any' in expect:
        got = resp.get('intent') or (resp.get('intents') or {}).get('primary')
        if got not in expect['intent_any']:
            fails.append(f"intent {got!r} not in {expect['intent_any']}")
    if resp.get('ui_plan') is not None and ui_mod is not None:
        ok, errors = ui_mod.validate_ui_plan(resp['ui_plan'], products)
        if not ok:
            fails.append(f"invalid ui_plan on chat response: {errors}")
    return fails


def check_intent(case, result):
    """Failure strings for backend.intent.classify output vs case expectation."""
    fails = []
    if not isinstance(result, dict):
        return [f'classify returned {type(result).__name__}, not dict']
    for key in ('intents', 'primary', 'language', 'budget', 'category',
                'preferred_brands', 'excluded_brands', 'references', 'confidence'):
        if key not in result:
            fails.append(f'missing key {key}')
    intents = result.get('intents') or []
    unknown = [i for i in intents if i not in INTENT_VOCAB]
    if unknown:
        fails.append(f'intents outside contract vocabulary: {unknown}')
    if result.get('primary') not in intents and intents:
        fails.append(f"primary {result.get('primary')!r} not in intents {intents}")
    if 'primary_any' in case and result.get('primary') not in case['primary_any']:
        fails.append(f"primary {result.get('primary')!r} not in {case['primary_any']} (intents={intents})")
    if 'language' in case and result.get('language') != case['language']:
        fails.append(f"language {result.get('language')!r} != {case['language']!r}")
    if 'language_any' in case and result.get('language') not in case['language_any']:
        fails.append(f"language {result.get('language')!r} not in {case['language_any']}")
    if 'category' in case and result.get('category') != case['category']:
        fails.append(f"category {result.get('category')!r} != {case['category']!r}")
    if 'budget' in case:
        exp, got = case['budget'], result.get('budget')
        if exp is None:
            if got:
                fails.append(f'expected no budget, got {got}')
        elif not got:
            fails.append(f'expected budget {exp}, got None')
        else:
            for side in ('min', 'max'):
                tol = exp[side] * case.get('budget_max_tolerance_pct', 0) / 100.0 \
                    if side == 'max' and exp.get(side) else 0.01
                if exp.get(side) is not None and (got.get(side) is None or
                        abs(float(got[side]) - exp[side]) > max(tol, 0.01)):
                    fails.append(f"budget.{side} {got.get(side)!r} != {exp[side]}")
            if 'strict' in exp and bool(got.get('strict')) != exp['strict']:
                fails.append(f"budget.strict {got.get('strict')!r} != {exp['strict']}")
            if got.get('min') is not None and got.get('max') is not None and got['min'] > got['max']:
                fails.append(f"reversed budget range returned as-is: {got}")
    if case.get('ambiguous'):
        got = result.get('budget')
        if got and got.get('max') is not None and float(result.get('confidence') or 0) >= 0.7:
            fails.append(f"ambiguous budget silently resolved with high confidence: {got} "
                         f"conf={result.get('confidence')}")
    for key in ('preferred_brands', 'excluded_brands'):
        if key in case:
            got = {str(b).casefold() for b in (result.get(key) or [])}
            missing = [b for b in case[key] if b.casefold() not in got]
            if missing:
                fails.append(f'{key} missing {missing}, got {result.get(key)}')
    if 'references_min' in case and len(result.get('references') or []) < case['references_min']:
        fails.append(f"references {result.get('references')} < {case['references_min']}")
    return fails


class CorpusShapeTests(unittest.TestCase):
    def test_counts_meet_brief(self):
        turns = sum(len(c['turns']) for c in CORPUS['chat_cases'])
        total = (len(CORPUS['intent_cases']) + len(CORPUS['category_identity']) + turns
                 + len(CORPUS['ui_plan_cases']) + len(CORPUS['product_validation']))
        multi = [c for c in CORPUS['chat_cases'] if len(c['turns']) > 1]
        journeys = [c for c in CORPUS['chat_cases'] if c['id'].startswith('JOURNEY')]
        self.assertGreaterEqual(total, 150, total)
        self.assertGreaterEqual(len(multi), 100, len(multi))
        self.assertEqual(len(journeys), 27)
        self.assertEqual({c['journey_category'] for c in journeys}, set(CORPUS['categories27']))
        langs = {c.get('language') for c in multi}
        self.assertTrue({'en', 'hi', 'te', 'hinglish'} <= langs, langs)

    def test_missing_contract_modules_reported(self):
        # Not a pass/fail on other streams: records which contracts are live.
        print('\n[conversation-intelligence] missing contract modules:', MISSING_MODULES or 'none')


@unittest.skipIf(intent_mod is None, INTENT_ERR or 'backend.intent missing')
class IntentContractTests(unittest.TestCase):
    def test_intent_cases(self):
        for case in CORPUS['intent_cases']:
            with self.subTest(case=case['id'], message=case['message']):
                fails = check_intent(case, intent_mod.classify(case['message']))
                self.assertEqual(fails, [], f"{case['id']} {case['message']!r}: {fails}")


@unittest.skipIf(state_mod is None, STATE_ERR or 'backend.conversation_state missing')
class ConversationStateTests(unittest.TestCase):
    def _turn(self, state, message):
        cls = intent_mod.classify(message, state) if intent_mod else {}
        return state_mod.apply_turn(state, cls, message)

    def test_budget_asked_once(self):
        s = self._turn(state_mod.new_state(), 'I need a laptop')
        self.assertTrue(state_mod.next_clarification(s), 'budget clarification expected')
        s = self._turn(s, 'under 60000')
        nxt = state_mod.next_clarification(s)
        self.assertFalse(nxt and 'budget' in str(nxt).casefold(),
                         f'budget re-asked after answer: {nxt}')

    def test_category_switch_preserves_budget_drops_brand(self):
        s = self._turn(state_mod.new_state(), 'HP laptop under 60000')
        s = self._turn(s, 'same budget shoes')
        blob = json.dumps(s, default=str).casefold()
        self.assertIn('60000', blob)
        self.assertNotIn('"hp"', blob.replace(' ', ''), f'incompatible brand kept: {s}')

    def test_resolve_references(self):
        s = self._turn(state_mod.new_state(), 'laptop under 60000')
        # References resolve against displayed products only; seed a shortlist
        # the way the chat layer would after returning results.
        s['displayed_products'] = [
            {'id': 'a', 'name': 'Samsung Galaxy Laptop', 'brand': 'Samsung'},
            {'id': 'b', 'name': 'HP Pavilion Laptop', 'brand': 'HP'}]
        for msg in ('compare first and second', 'that Samsung one', 'दोनों compare करो'):
            with self.subTest(message=msg):
                cls = intent_mod.classify(msg, s) if intent_mod else {}
                refs = state_mod.resolve_references(s, cls)
                self.assertTrue(refs, f'no references resolved for {msg!r}')


@unittest.skipIf(ui_mod is None, UI_ERR or 'backend.ui_plan missing')
class UiPlanContractTests(unittest.TestCase):
    def test_validate_ui_plan_cases(self):
        for case in CORPUS['ui_plan_cases']:
            with self.subTest(case=case['id']):
                products = [{'id': f"{1:024x}"}] if case.get('check_products') else None
                ok, errors = ui_mod.validate_ui_plan(case['plan'], products)
                self.assertEqual(bool(ok), case['valid'], f"{case['id']}: errors={errors}")

    def test_build_ui_plan_component_vocabulary(self):
        plan = None
        state = state_mod.new_state() if state_mod else {}
        for args, kwargs in [(('greeting', state), {}),
                             (({'primary': 'greeting', 'intents': ['greeting']}, state), {}),
                             (({'text': 'Hi', 'products': []},), {}),
                             ((), {'text': 'Hi', 'products': []})]:
            try:
                plan = ui_mod.build_ui_plan(*args, **kwargs)
                break
            except TypeError:
                continue
        self.assertIsNotNone(plan, 'build_ui_plan accepted none of the documented call shapes')
        comps = plan.get('components') if isinstance(plan, dict) else plan
        self.assertTrue(comps, plan)
        for comp in comps:
            self.assertIn(comp.get('type'), COMPONENT_TYPES, comp)
        ok, errors = ui_mod.validate_ui_plan(plan, [])
        self.assertTrue(ok, errors)


@unittest.skipIf(schema_mod is None, SCHEMA_ERR or 'backend.category_schemas missing')
class CategorySchemaContractTests(unittest.TestCase):
    def test_27_schemas(self):
        schemas = schema_mod.CATEGORY_SCHEMAS
        keys = set(schemas.keys()) if isinstance(schemas, dict) else {s.get('category') or s.get('name') for s in schemas}
        self.assertEqual(keys, set(CORPUS['categories27']))
        for cat in CORPUS['categories27']:
            with self.subTest(category=cat):
                self.assertTrue(schema_mod.schema_for(cat), cat)
                self.assertIsInstance(schema_mod.filters_for(cat), (list, tuple, dict))

    def test_validate_product_cases(self):
        for case in CORPUS['product_validation']:
            with self.subTest(case=case['id']):
                got = schema_mod.validate_product(case['category'], dict(case['product']))
                self.assertEqual(bool(got.get('valid')), case['valid'], f"{case['id']}: {got}")
                if case.get('issue_any'):
                    blob = json.dumps(got, default=str).casefold()
                    self.assertTrue(any(k in blob for k in case['issue_any']),
                                    f"{case['id']}: no expected issue in {got}")
                if case.get('uncertain_any'):
                    # uncertain may be a bool or a list; unknown fields may be
                    # named in issues. Either satisfies "unknown, not invented".
                    blob = json.dumps([got.get('uncertain'), got.get('issues')],
                                      default=str).casefold()
                    self.assertTrue(any(k in blob for k in case['uncertain_any']),
                                    f"{case['id']}: uncertain should name unknown fields: {got}")

    def test_comparison_compatible(self):
        laptop = dict(name='Lenovo Laptop', category='Laptops', price=54990)
        laptop2 = dict(name='HP Laptop', category='Laptops', price=52990)
        shoes = dict(name='Nike Shoes', category='Footwear', price=2499)
        self.assertTrue(schema_mod.comparison_compatible(laptop, laptop2))
        self.assertFalse(schema_mod.comparison_compatible(laptop, shoes))


class CategoryIdentityTests(unittest.TestCase):
    """Runs today via taxonomy.classify; validate_product added when present."""

    def test_identity_cases(self):
        from backend.taxonomy import classify
        src = 'https://www.kaggle.com/datasets/example/fixture'
        for case in CORPUS['category_identity']:
            with self.subTest(case=case['id'], title=case['title']):
                got = classify({'name': case['title'], 'category': case['stored_category'],
                                'source': src, 'specs': {}})[1]
                if 'expected_category' in case:
                    self.assertEqual(got, case['expected_category'], case['title'])
                if 'not_category' in case:
                    self.assertNotEqual(got, case['not_category'],
                                        f"{case['title']!r} stored as {case['stored_category']} "
                                        f"must not classify as {case['not_category']}")
                if schema_mod is not None:
                    verdict = schema_mod.validate_product(
                        case['stored_category'],
                        {'name': case['title'], 'category': case['stored_category'],
                         'brand': 'FixtureBrand', 'price': 49999, 'currency': 'INR',
                         'rating': 4.0, 'review_count': 10, 'specs': {}})
                    self.assertEqual(bool(verdict.get('valid')), case['valid'],
                                     f"{case['id']}: {verdict}")


class ChatCorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.env = setup_fixture_db()
        from backend.shopping import shopping_chat
        cls.chat = staticmethod(shopping_chat)

    @classmethod
    def tearDownClass(cls):
        cls.env.stop(); cls.tmp.cleanup()

    def test_chat_cases(self):
        for case in CORPUS['chat_cases']:
            sid = None
            for turn in case['turns']:
                with self.subTest(case=case['id'], message=turn['message']):
                    try:
                        resp = self.chat(turn['message'], session_id=sid)
                    except Exception as exc:
                        self.fail(f"{case['id']} {turn['message']!r} raised "
                                  f"{type(exc).__name__}: {exc}")
                    sid = resp.get('session_id') or sid
                    fails = check_turn(resp, turn['expect'])
                    self.assertEqual(fails, [], f"{case['id']} {turn['message']!r}: {fails}")


class ChatBehaviourTests(unittest.TestCase):
    """Auth/persistence, backend failure, unknown-evidence honesty."""

    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.env = setup_fixture_db()
        from fastapi.testclient import TestClient
        from backend.main import app
        cls.client = TestClient(app, headers={'X-ShopSmart-Guest': 'a' * 64},
                                raise_server_exceptions=False)
        cls.client.__enter__()
        cls.limit = patch('backend.main.guest_limit'); cls.limit.start()

    @classmethod
    def tearDownClass(cls):
        cls.limit.stop(); cls.client.__exit__(None, None, None)
        cls.env.stop(); cls.tmp.cleanup()

    def post(self, message, **kw):
        return self.client.post('/api/chat', json={'message': message, **kw})

    def test_guest_requires_device_credential(self):
        from fastapi.testclient import TestClient
        from backend.main import app
        bare = TestClient(app, raise_server_exceptions=False)
        r = bare.post('/api/chat', json={'message': 'shoes under 2000'})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.client.get('/api/workspace').status_code, 401)

    def test_session_persistence_and_isolation(self):
        d = self.post('laptop under 60000').json()
        sid = d['session_id']
        again = self.post('Hi', session_id=sid).json()
        self.assertEqual(again['preferences'].get('budget'), 60000)
        other = self.client.post('/api/chat', json={'message': 'Hi', 'session_id': sid},
                                 headers={'X-ShopSmart-Guest': 'b' * 64})
        self.assertIn(other.status_code, (403, 404))
        missing = self.post('Hi', session_id='does-not-exist')
        self.assertIn(missing.status_code, (400, 404, 422))

    def test_reversed_budget_is_client_error_not_500(self):
        r = self.post('laptop between 20k and 10k')
        self.assertLess(r.status_code, 500, r.text)
        if r.status_code == 200:  # clarified instead of erroring: also acceptable
            self.assertEqual(r.json()['products'], [])

    def test_backend_failure_never_fabricates(self):
        with patch('backend.master.recommend', side_effect=RuntimeError('db down')):
            r = self.post('laptop under 60000')
        self.assertGreaterEqual(r.status_code, 400, r.text)
        self.assertNotIn('Lenovo IdeaPad', r.text)

    def test_missing_rating_is_unknown_not_invented(self):
        d = self.post('Adidas running shoes under 3000').json()
        for p in d['products']:
            if p['brand'] == 'Adidas':
                self.assertIsNone(p.get('rating'))
        blob = (d.get('conclusion') or '') + d['text']
        self.assertNotRegex(blob, r'Adidas[^.]*\d\.\d/5')

    def test_duplicate_fingerprints_deduped(self):
        from backend.identity import dedupe_variants
        rows = [{'name': 'Noise Smartwatch Bluetooth Calling', 'category': 'Smartwatches', 'price': 1499},
                {'name': 'Noise Smartwatch Bluetooth Calling', 'category': 'Smartwatches', 'price': 1499},
                {'name': 'Fire-Boltt Smartwatch Bluetooth Calling', 'category': 'Smartwatches', 'price': 1299}]
        self.assertEqual(len(dedupe_variants(rows)), 2)

    def test_implausible_price_not_headline(self):
        d = self.post('smartphone under 15000').json()
        self.assertTrue(d['products'])
        self.assertNotEqual(d['products'][0]['price'], 99)
        self.assertTrue(all(p['price'] <= 15000 for p in d['products']))


if __name__ == '__main__':
    unittest.main()
