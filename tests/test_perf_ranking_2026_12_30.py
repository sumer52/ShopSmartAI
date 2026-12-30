"""Regression tests for the 2026-12-30 staging performance P1 fix pass.

Live evidence (PR #7 verification): q=laptop timed out / 54 s, search
502s, HP-exclusion chat 49 s, iPhone-case chat 36 s and ranked lens /
screen protectors above real cases; Lava A2 Dark Blue/Blue duplicate
pair and Lakme lip colour in Footwear strict browse remained.

Covered here: accessory sub-type ranking (chat, search, best picks),
residual dedupe/identity guards, shared light-pool caching/coalescing
behaviour, and a synthetic laptop-scale timing guard (generous bounds;
scripts/perf_profile.py is the full 17k-row profile).
"""
import os, tempfile, threading, time, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.catalog import ingest, transaction
from backend import master
from backend.identity import (accessory_subtype, accessory_subtype_rank,
                              browse_exclusion, dedupe_variants,
                              primary_identity)
from backend.best_picks import select_best
from backend.main import app


def fx(n, name, cat, price, brand='', specs=None, **extra):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                **{'rating': None, **extra})


class AccessorySubtypeUnitTests(unittest.TestCase):
    def test_subtype_by_first_accessory_noun(self):
        self.assertEqual(
            accessory_subtype('Camera Lens Protector Case Cover for iPhone 15'),
            'screen_protector')
        self.assertEqual(
            accessory_subtype('Tempered Glass Screen Protector for iPhone 15'),
            'screen_protector')
        self.assertEqual(
            accessory_subtype('Back Cover Case for iPhone 15 Silicone'),
            'case')
        # Case bundle that includes a protector is still a case.
        self.assertEqual(
            accessory_subtype('iPhone 15 Case Cover with Tempered Glass'),
            'case')
        self.assertEqual(accessory_subtype_rank(
            'Camera Lens Protector Case Cover for iPhone 15', 'case'), 1)
        self.assertEqual(accessory_subtype_rank(
            'Back Cover Case for iPhone 15', 'case'), 0)
        self.assertEqual(accessory_subtype_rank(
            'Tempered Glass for iPhone 15', 'screen_protector'), 0)

    def test_best_picks_respect_subtype(self):
        products = [
            {'id': '1', 'name': 'Camera Lens Protector Case Cover for iPhone 15',
             'brand': 'LensCo', 'category': 'Fashion Accessories',
             'price': 109, 'currency': 'INR', 'specs': {}},
            {'id': '2', 'name': 'Screen Protector Tempered Glass Case for iPhone 15',
             'brand': 'GlassCo', 'category': 'Fashion Accessories',
             'price': 99, 'currency': 'INR', 'specs': {}},
            {'id': '3', 'name': 'ZedGear Silicone Back Cover Case for iPhone 15',
             'brand': 'ZedGear', 'category': 'Fashion Accessories',
             'price': 119, 'currency': 'INR', 'specs': {}},
            {'id': '4', 'name': 'WOW IMAGINE Back Cover for iPhone 15',
             'brand': 'WOW', 'category': 'Fashion Accessories',
             'price': 129, 'currency': 'INR', 'specs': {}},
        ]
        result = select_best(products, {'accessory_kind': 'case'})
        self.assertIn('Back Cover', result['best_overall']['name'])
        self.assertNotIn('Protector', result['best_overall']['name'])
        if result['best_value']:
            self.assertNotIn('Protector', result['best_value']['name'])
        self.assertEqual(result['constraints']['accessory_kind'], 'case')


class ResidualIdentityUnitTests(unittest.TestCase):
    def test_lava_dark_blue_blue_one_slot_missing_spec_compatible(self):
        rows = [
            {'id': '1', 'name': 'Lava A2 Smartphone Dark Blue 4GB RAM 64GB Storage',
             'category': 'Smartphones', 'price': 1132,
             'attributes': {'ram_gb': {'value': '4'}}},
            {'id': '2', 'name': 'Lava A2 Smartphone Blue 4GB RAM 64GB Storage',
             'category': 'Smartphones', 'price': 1132},
            # Conflicting recorded RAM must not merge through the
            # spec-less row.
            {'id': '3', 'name': 'Lava A2 Smartphone Blue 4GB RAM 64GB Storage',
             'category': 'Smartphones', 'price': 1299,
             'attributes': {'ram_gb': {'value': '6'}}},
        ]
        kept = dedupe_variants(rows)
        self.assertEqual([k['id'] for k in kept], ['1', '3'])
        self.assertEqual(kept[0]['variant_count'], 2)
        self.assertIn('Dark Blue', kept[0]['variant_colours'])
        self.assertIn('Blue', kept[0]['variant_colours'])

    def test_lip_colour_out_of_footwear(self):
        ident = primary_identity('Lakme Absolute Matte Lip Colour Crimson',
                                 'Footwear', 'Shoes')
        self.assertEqual(ident['candidate_category'],
                         'Beauty & Personal Care')
        self.assertTrue(browse_exclusion(
            'Lakme Absolute Matte Lip Colour Crimson', 'Footwear', 'Shoes'))
        self.assertTrue(browse_exclusion(
            'Matte Lipstick Shade 12', 'Footwear', 'Shoes'))
        self.assertIsNone(browse_exclusion(
            'Nike Running Shoes Size UK 9', 'Footwear', 'Shoes'))
        # A lipstick holder is an organizer, not makeup.
        self.assertNotEqual(
            (primary_identity('Lipstick Holder Organizer Stand',
                              'Home & Kitchen', 'Storage') or {})
            .get('candidate_type'), 'Makeup')


class PerfRankingHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '', 'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        rows = [
            fx(1, 'Camera Lens Protector Case Cover for iPhone 15',
               'Fashion Accessories', 109, 'LensCo'),
            fx(2, 'Camera Lens Protector Guard Case for iPhone 15',
               'Fashion Accessories', 109, 'LensCo'),
            fx(3, 'Screen Protector Tempered Glass Case for iPhone 15',
               'Fashion Accessories', 99, 'GlassCo'),
            fx(4, 'ZedGear Silicone Back Cover Case for iPhone 15',
               'Fashion Accessories', 119, 'ZedGear'),
            fx(5, 'WOW IMAGINE Back Cover for iPhone 15',
               'Fashion Accessories', 129, 'WOW'),
            fx(6, 'Apple iPhone 15 128GB Storage Smartphone',
               'Smartphones', 69999, 'Apple'),
            fx(7, 'Lava A2 Smartphone Dark Blue 4GB RAM 64GB Storage',
               'Smartphones', 1132, 'Lava', {'ram_gb': '4'}),
            fx(8, 'Lava A2 Smartphone Blue 4GB RAM 64GB Storage',
               'Smartphones', 1132, 'Lava'),
            fx(9, 'Lava A3 Smartphone Black 4GB RAM 64GB Storage',
               'Smartphones', 1099, 'Lava'),
            fx(10, 'Lakme Absolute Matte Lip Colour Crimson',
               'Footwear', 400, 'Lakme'),
            fx(11, 'Running Shoes Sports Sneakers Size UK 9 Black',
               'Footwear', 999, 'SportCo'),
            fx(12, 'Flip Flops Slippers Size UK 8 Blue',
               'Footwear', 363, 'SportCo'),
        ]
        # Laptop-scale pool (smaller than the 17k profile fixture so
        # the suite stays fast; bounds below are generous).
        brands = [('HP', 'Pavilion'), ('Dell', 'Inspiron'),
                  ('Lenovo', 'IdeaPad'), ('Asus', 'Vivobook')]
        for i in range(3000):
            brand, model = brands[i % len(brands)]
            rows.append(fx(
                100 + i,
                f'{brand} {model} {1000 + i} Laptop Intel Core i5 '
                f'16GB RAM 512GB SSD 15.6 inch Windows 11 Silver',
                'Laptops', 29990 + (i * 37) % 60000, brand,
                {'ram_gb': '16', 'storage_gb': '512',
                 'cpu_name': 'Intel Core i5'}))
        ingest(rows)
        master.migrate()
        # Simulate live stored pollution (lip colour typed as Shoes).
        with transaction() as c:
            cid = master.q(c, "SELECT id FROM categories WHERE name='Footwear'"
                           ).fetchone()[0]
            sub = master.q(c, 'SELECT id FROM subcategories '
                              'WHERE category_id=? LIMIT 1', (cid,)).fetchone()[0]
            master.q(c, 'UPDATE product_classifications SET category_id=?,'
                        'subcategory_id=?,product_type=?,product_type_key=? '
                        'WHERE product_id=?',
                     (cid, sub, 'Shoes', 'shoes', f'{10:024x}'))
        master.clear_cache()
        cls.client = TestClient(app, headers={'X-ShopSmart-Guest': 'c' * 64})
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

    def test_iphone_case_chat_cases_first_best_pick_case(self):
        d = self.chat('iPhone 15 case')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertIn('Back Cover', names[0], names)
        self.assertNotIn('Protector', names[0], names)
        # Every real case ranks above every protector.
        case_idx = [i for i, n in enumerate(names) if 'Back Cover' in n]
        prot_idx = [i for i, n in enumerate(names) if 'Protector' in n]
        if prot_idx:
            self.assertLess(max(case_idx), min(prot_idx), names)
        self.assertIn('Back Cover', d['best_picks']['best_overall']['name'])
        self.assertEqual(
            d['best_picks']['constraints'].get('accessory_kind'), 'case')

    def test_iphone_case_search_api_cases_first(self):
        r = self.client.get('/api/products/search',
                            params={'q': 'iPhone 15 case', 'limit': 10})
        self.assertEqual(r.status_code, 200, r.text)
        names = [p['name'] for p in r.json()['items']]
        self.assertIn('Back Cover', names[0], names)

    def test_residual_browse_pollution(self):
        r = self.client.get('/api/products/search', params={
            'category': 'Smartphones', 'sort': 'price_asc', 'limit': 50})
        names = [p['name'] for p in r.json()['items']]
        self.assertEqual(len([n for n in names if 'Lava A2' in n]), 1, names)
        r = self.client.get('/api/products/search', params={
            'category': 'Footwear', 'sort': 'price_asc', 'limit': 50})
        names = [p['name'] for p in r.json()['items']]
        self.assertFalse(any('Lip Colour' in n for n in names), names)
        self.assertTrue(any('Flip Flops' in n for n in names), names)

    def test_laptop_search_warm_and_concurrent(self):
        master.clear_cache()
        start = time.perf_counter()
        rows, total = master.paginated({'q': 'laptop', 'currency': 'INR'},
                                       1, 24)
        cold = time.perf_counter() - start
        self.assertEqual(total, 3000)
        self.assertIn('Laptop', rows[0]['name'])
        self.assertLess(cold, 5.0, f'cold q=laptop {cold:.2f}s')
        start = time.perf_counter()
        master.paginated({'q': 'laptop', 'currency': 'INR'}, 1, 24)
        warm = time.perf_counter() - start
        self.assertLess(warm, 2.0, f'warm q=laptop {warm:.2f}s')
        # Shared pool: facets + count reuse the search pool computation.
        self.assertGreater(master.cache_stats()['pool_rows'], 0)
        self.assertEqual(
            master.count_matches({'q': 'laptop', 'currency': 'INR'}), 3000)
        # Concurrent identical searches coalesce; none error or hang.
        master.clear_cache()
        errors, totals = [], []

        def run():
            try:
                totals.append(master.paginated(
                    {'q': 'laptop', 'currency': 'INR'}, 1, 24)[1])
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        threads = [threading.Thread(target=run) for _ in range(5)]
        start = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        wall = time.perf_counter() - start
        self.assertFalse(errors)
        self.assertEqual(totals, [3000] * 5)
        self.assertLess(wall, 10.0, f'5 concurrent q=laptop {wall:.2f}s')

    def test_hp_exclusion_chat_no_hp(self):
        d = self.chat('HP nahi chahiye, laptop dikhao under 60000')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertFalse(any(n.startswith('HP ') for n in names), names)
        self.assertTrue(all(p['price'] <= 60000 for p in d['products']))


if __name__ == '__main__':
    unittest.main()
