"""Regression tests for the two PR #8 live staging gaps (2026-12-30).

Live evidence (PR #8 verification, staging commit 4243863):
1. Chat "iPhone 15 case": #1 and best_overall were the Case-Mania
   tempered-glass screen protector (Rs109); real cases were #2-#5
   (ZedGear Rs119 = best_value). Search API for the same query was
   pure real back covers. Root cause: accessory_subtype used
   first-accessory-noun, and the brand prefix "Case-Mania" contains
   the word "Case", so the protector classified as a case; chat
   value scoring then promoted the cheap protector while search
   relevance scoring buried it.
2. Smartphones browse #2/#3: Lava A2 Dark Blue / Blue duplicate pair,
   both Rs1,132, no variant metadata, strict total 1,282 unchanged.
   Root cause: titles are identical except "... | 9 Regional
   Languages - Dark Blue" vs "... | and 9 Regional Languages - Blue";
   the stray connector "and" split the colour-stripped variant key.

Exact live titles are used as fixtures below.
"""
import os, tempfile, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.catalog import ingest
from backend import master
from backend.identity import (accessory_subtype, dedupe_variants,
                              filter_exact_accessory)
from backend.best_picks import select_best
from backend.main import app

CASE_MANIA = ('Case-Mania® Military-Grade Gorilla Tempered Glass Screen '
              'Protector Compatible for iPhone 15 / iPhone 16 With Edge '
              'To Edge Coverage And Easy Installation kit (6.1 Inches)')
ZEDGEAR = ('ZedGear Case for iPhone 15 Silicone Case Clear Transparent '
           'Shockproof Scratch Resistant Protective Phone Soft Silicone '
           'Slim Cover for iPhone 15 (Transparent)')
WOW = ('WOW IMAGINE Ultra-Hybrid Back Case Cover for iPhone 15 '
       'Compatible with MagSafe | Sleek Hard Crystal Clear Back | Drop '
       '& Camera Protection | Shockproof Mobile Case For iPhone 15 '
       '(PC & TPU, Transparent)')
PROLET = ('Prolet Case Cover Compatible with iPhone 15 Case Cover Clear '
          'Transparent Shockproof Protective Phone Soft Silicone Slim '
          'Cover Compatible with iPhone 15 (Transparent)')
FASHIONURY = ('Fashionury Designer Printed Soft Silicone Back Case '
              'Cover for Apple iPhone 15 Back Cover for Apple iPhone 15 '
              '-D1030')
LAVA_DARK = ("Lava A2 Smart (2025) Dual SIM Keypad Mobile Phone - "
             "2.4'' Big Display | Built-in UPI Payments | 1200mAh "
             "Battery | Bluetooth Feature | Camera | Auto Call "
             "Recording | 9 Regional Languages - Dark Blue")
LAVA_BLUE = ("Lava A2 Smart (2025) Dual SIM Keypad Mobile Phone - "
             "2.4'' Big Display | Built-in UPI Payments | 1200mAh "
             "Battery | Bluetooth Feature | Camera | Auto Call "
             "Recording | and 9 Regional Languages - Blue")


def fx(n, name, cat, price, brand='', specs=None):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                rating=None)


class AccessorySubtypeLiveTitleTests(unittest.TestCase):
    def test_case_mania_brand_prefix_is_not_a_case(self):
        self.assertEqual(accessory_subtype(CASE_MANIA), 'screen_protector')
        for title in (ZEDGEAR, WOW, PROLET, FASHIONURY):
            self.assertEqual(accessory_subtype(title), 'case', title)

    def test_brand_and_marketing_mentions(self):
        self.assertEqual(accessory_subtype(
            'Case Mania Tempered Glass Screen Protector for iPhone 15'),
            'screen_protector')
        self.assertEqual(accessory_subtype(
            'Cover-King Screen Protector Tempered Glass for iPhone 15'),
            'screen_protector')
        self.assertEqual(accessory_subtype(
            'Case-Friendly Tempered Glass for iPhone 15'),
            'screen_protector')
        self.assertEqual(accessory_subtype(
            'Camera Lens Protector Case Cover for iPhone 15'),
            'screen_protector')
        # Genuine case bundles stay cases.
        self.assertEqual(accessory_subtype(
            'iPhone 15 Case Cover with Tempered Glass'), 'case')
        self.assertEqual(accessory_subtype(
            'Back Cover Case for iPhone 15 + Screen Protector'), 'case')
        self.assertEqual(accessory_subtype(
            'Back Cover Case for iPhone 15 Silicone'), 'case')

    def test_exact_filter_and_honest_empty(self):
        rows = [{'name': CASE_MANIA}, {'name': ZEDGEAR}]
        self.assertEqual(filter_exact_accessory(rows, 'case'),
                         [{'name': ZEDGEAR}])
        # No exact case recorded: near accessory stays (labelled by
        # callers), never silently presented as a case.
        self.assertEqual(filter_exact_accessory(rows[:1], 'case'),
                         rows[:1])
        self.assertEqual(filter_exact_accessory(rows, 'screen_protector'),
                         [{'name': CASE_MANIA}])

    def test_best_picks_never_protector_for_case_query(self):
        products = [
            {'id': '1', 'name': CASE_MANIA, 'brand': None,
             'category': 'Computer Accessories', 'price': 109,
             'currency': 'INR', 'specs': {}},
            {'id': '2', 'name': ZEDGEAR, 'brand': None,
             'category': 'Computer Accessories', 'price': 119,
             'currency': 'INR', 'specs': {}},
            {'id': '3', 'name': WOW, 'brand': 'Wow',
             'category': 'Computer Accessories', 'price': 129,
             'currency': 'INR', 'specs': {}},
        ]
        result = select_best(products, {'accessory_kind': 'case'})
        self.assertEqual(accessory_subtype(
            result['best_overall']['name']), 'case')
        if result['best_value']:
            self.assertEqual(accessory_subtype(
                result['best_value']['name']), 'case')
        self.assertTrue(all(
            accessory_subtype(p['name']) == 'case'
            for p in result['more']))

    def test_best_picks_honest_label_when_no_case(self):
        result = select_best(
            [{'id': '1', 'name': CASE_MANIA, 'brand': None,
              'category': 'Computer Accessories', 'price': 109,
              'currency': 'INR', 'specs': {}}],
            {'accessory_kind': 'case'})
        self.assertIn('Case-Mania', result['best_overall']['name'])
        self.assertTrue(any('Not a case/cover' in u for u in
                            result['best_overall']['unknowns']),
                        result['best_overall']['unknowns'])


class LavaDedupeLiveTitleTests(unittest.TestCase):
    def test_exact_live_pair_one_slot(self):
        rows = [
            {'id': '1', 'name': LAVA_DARK, 'category': 'Smartphones',
             'price': 1132, 'brand': 'Lava'},
            {'id': '2', 'name': LAVA_BLUE, 'category': 'Smartphones',
             'price': 1132, 'brand': 'Lava'},
        ]
        kept = dedupe_variants(rows)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['variant_count'], 2)
        self.assertEqual(kept[0]['variant_colours'],
                         ['Dark Blue', 'Blue'])

    def test_descriptor_and_spec_format_differences(self):
        rows = [
            {'id': '1', 'name': 'Lava A2 Smartphone Dark Blue',
             'category': 'Smartphones', 'price': 1132, 'brand': 'Lava',
             'attributes': {'ram_gb': {'value': '4'}}},
            {'id': '2', 'name': 'Lava A2 Mobile Phone Blue',
             'category': 'Smartphones', 'price': 1132, 'brand': 'Lava',
             'attributes': {'ram_gb': {'value': '4 GB'}}},
        ]
        self.assertEqual(len(dedupe_variants(rows)), 1)

    def test_near_merge_guards(self):
        base = {'category': 'Smartphones', 'price': 1132,
                'brand': 'Lava'}
        # Different model never merges through generic descriptors.
        rows = [dict(base, id='1', name='Lava A2 Smartphone Dark Blue'),
                dict(base, id='2', name='Lava A3 Mobile Phone Blue')]
        self.assertEqual(len(dedupe_variants(rows)), 2)
        # Bundle-priced near duplicate does not merge.
        rows = [dict(base, id='1', name='Lava A2 Smartphone Dark Blue'),
                dict(base, id='2', name='Lava A2 Mobile Phone Blue',
                     price=2499)]
        self.assertEqual(len(dedupe_variants(rows)), 2)
        # Conflicting recorded specs do not merge.
        rows = [dict(base, id='1', name='Lava A2 Smartphone Dark Blue',
                     attributes={'ram_gb': {'value': '4'}}),
                dict(base, id='2', name='Lava A2 Mobile Phone Blue',
                     attributes={'ram_gb': {'value': '6'}})]
        self.assertEqual(len(dedupe_variants(rows)), 2)
        # Different brand does not merge.
        rows = [dict(base, id='1', name='Lava A2 Smartphone Dark Blue'),
                dict(base, id='2', name='Lava A2 Mobile Phone Blue',
                     brand='Nokia')]
        self.assertEqual(len(dedupe_variants(rows)), 2)


class Pr8GapHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '', 'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        rows = [
            fx(1, CASE_MANIA, 'Computer Accessories', 109),
            fx(2, ZEDGEAR, 'Computer Accessories', 119),
            fx(3, WOW, 'Computer Accessories', 129, 'Wow'),
            fx(4, PROLET, 'Computer Accessories', 139),
            fx(5, FASHIONURY, 'Computer Accessories', 141),
            fx(6, LAVA_DARK, 'Smartphones', 1132, 'Lava'),
            fx(7, LAVA_BLUE, 'Smartphones', 1132, 'Lava'),
            fx(8, "Lava A3 Smart (2025) Dual SIM Keypad Mobile Phone "
                  "- 2.4'' Big Display | 1200mAh Battery | Bluetooth "
                  "Feature | Camera - Black", 'Smartphones',
               1099, 'Lava'),
            fx(9, 'HP Pavilion 15 Laptop Intel Core i5 16GB RAM '
                  '512GB SSD Silver', 'Laptops', 55990, 'HP',
               {'ram_gb': '16', 'storage_gb': '512'}),
            fx(10, 'Asus Vivobook 15 Laptop Intel Core i7 16GB RAM '
                   '512GB SSD Silver', 'Laptops', 59990, 'Asus',
               {'ram_gb': '16', 'storage_gb': '512'}),
            fx(11, 'Acer Aspire Lite Laptop Intel Core i5 16GB RAM '
                   '512GB SSD Silver', 'Laptops', 46990, 'Acer',
               {'ram_gb': '16', 'storage_gb': '512'}),
        ]
        ingest(rows)
        master.migrate()
        master.clear_cache()
        cls.client = TestClient(app, headers={'X-ShopSmart-Guest': 'd' * 64})
        cls.client.__enter__()
        cls.limit = patch('backend.main.guest_limit')
        cls.limit.start()

    @classmethod
    def tearDownClass(cls):
        cls.limit.stop()
        cls.client.__exit__(None, None, None)
        cls.env.stop()
        cls.tmp.cleanup()

    def chat(self, message):
        r = self.client.post('/api/chat', json={'message': message})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_chat_iphone_case_cases_only_best_pick_case(self):
        d = self.chat('iPhone 15 case')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertFalse(any('Case-Mania' in n for n in names), names)
        self.assertTrue(all(accessory_subtype(n) == 'case'
                            for n in names), names)
        self.assertEqual(d['matching_count'], 4, d)
        self.assertEqual(accessory_subtype(
            d['best_picks']['best_overall']['name']), 'case')
        if d['best_picks']['best_value']:
            self.assertEqual(accessory_subtype(
                d['best_picks']['best_value']['name']), 'case')

    def test_search_api_iphone_case_pure_and_total_exact(self):
        r = self.client.get('/api/products/search',
                            params={'q': 'iPhone 15 case', 'limit': 10})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        names = [p['name'] for p in body['items']]
        self.assertEqual(body['total'], 4, names)
        self.assertFalse(any('Case-Mania' in n for n in names), names)

    def test_chat_protector_query_gets_protector(self):
        d = self.chat('iPhone 15 screen protector')
        names = [p['name'] for p in d['products']]
        self.assertTrue(any('Case-Mania' in n for n in names), names)
        self.assertEqual(accessory_subtype(
            d['best_picks']['best_overall']['name']),
            'screen_protector')

    def test_chat_no_exact_case_honest_label(self):
        # Only the Case-Mania protector is recorded for iPhone 16.
        d = self.chat('iPhone 16 case')
        names = [p['name'] for p in d['products']]
        self.assertTrue(any('Case-Mania' in n for n in names), d)
        labels = [label for p in d['products']
                  for label in (p.get('labels') or [])]
        self.assertTrue(any('Not a case/cover' in label
                            for label in labels), labels)

    def test_browse_smartphones_lava_one_slot_total_decrements(self):
        r = self.client.get('/api/products/search', params={
            'category': 'Smartphones', 'sort': 'price_asc', 'limit': 50})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        lava = [p for p in body['items'] if 'Lava A2' in p['name']]
        self.assertEqual(len(lava), 1, body)
        self.assertEqual(lava[0]['variant_count'], 2)
        self.assertEqual(lava[0]['variant_colours'],
                         ['Dark Blue', 'Blue'])
        # A3 + one Lava A2 slot (was 3 rows before the fix).
        self.assertEqual(body['total'], 2, body)

    def test_recommend_cache_key_canonicalization(self):
        master.clear_cache()
        f1 = {'category': 'Laptops', 'currency': 'INR',
              'max_price': 60000, 'exclude_brands': ['HP']}
        top1, count1 = master.recommend(f1, (), ())
        stats1 = master.cache_stats()
        # Semantically identical: float budget, brand casing/order,
        # explicit sort, duplicated priorities, priorities inside f.
        f2 = {'exclude_brands': ['hp'], 'max_price': 60000.0,
              'currency': 'inr', 'category': 'Laptops',
              'sort': 'recommended', 'priorities': ['camera']}
        top2, count2 = master.recommend(f2, (), ())
        stats2 = master.cache_stats()
        self.assertEqual([p['id'] for p in top1],
                         [p['id'] for p in top2])
        self.assertEqual(count1, count2)
        self.assertEqual(stats1['rank_entries'], stats2['rank_entries'])
        self.assertFalse(any(p['brand'] == 'HP' for p in top1))
        # Pool sharing across q casing/whitespace.
        master.clear_cache()
        master.light_matches({'q': 'iPhone 15 case', 'currency': 'INR'})
        pools = master.cache_stats()['pool_entries']
        master.light_matches({'q': '  iphone   15 CASE ',
                              'currency': 'inr'})
        self.assertEqual(master.cache_stats()['pool_entries'], pools)


if __name__ == '__main__':
    unittest.main()
