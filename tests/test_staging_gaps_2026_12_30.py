"""Regression tests for the 2026-12-30 staging-verification gaps.

Live evidence (docs/STAGING_VERIFICATION_2026-12-30.md, build 7e23d87):
CORS preflight from the Vercel origin 400; duplicate colour variants in
top-5 (Galaxy M06, Galaxy A35 Navy/Iceblue); chat "iPhone 15 case"
0 products; "good camera" not captured; category-browse pollution
(power bank in Smartphones, AC remote holder in Appliances, ₹1 items,
shoe liners, face masks, organizer, PC case fan, duplicate smartwatch
pairs, obsolete Atom laptops); condition unknown vs new.

Stored pollution is simulated by reassigning classifications in the
isolated test DB only (classify() at ingest would otherwise repair the
fixtures, unlike the live Neon catalog). No live DB is touched.
"""
import os, tempfile, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.catalog import ingest, transaction
from backend import master
from backend.identity import (accessory_match, browse_exclusion,
                              dedupe_variants, parse_accessory_query,
                              placeholder_price)
from backend.intent import extract_priorities
from backend.best_picks import extract_constraints, select_best
from backend.main import app, frontend_origins, parse_frontend_origins


def fx(n, name, cat, price, brand='', specs=None, **extra):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                **{'rating': None, **extra})


class CorsTests(unittest.TestCase):
    def test_parse_robust(self):
        raw = (' https://Example.com/ ,https://foo.vercel.app/path;'
               '"https://bar.example" https://example.com '
               'http://localhost:5173')
        self.assertEqual(parse_frontend_origins(raw),
                         ['https://example.com', 'https://foo.vercel.app',
                          'https://bar.example', 'http://localhost:5173'])

    def test_wildcard_and_invalid_dropped(self):
        self.assertEqual(parse_frontend_origins('*,https://*.vercel.app,notaurl,ftp://x.example'),
                         [])

    def test_known_first_party_always_allowed(self):
        origins = frontend_origins('')
        self.assertIn('https://shopsmartai-app.vercel.app', origins)
        # ECC security: staging/localhost no longer trusted by default;
        # staging service lists its preview in FRONTEND_ORIGINS env.
        self.assertNotIn('https://shopsmartai-9bjr6qpen-sumer7.vercel.app', origins)
        self.assertIn('https://shopsmartai-9bjr6qpen-sumer7.vercel.app', frontend_origins('https://shopsmartai-9bjr6qpen-sumer7.vercel.app'))
        self.assertNotIn('*', origins)
        # Even a stale Render env value cannot lock out the real frontend.
        self.assertIn('https://shopsmartai-app.vercel.app',
                      frontend_origins('http://localhost:5173'))


class PriorityAndConditionUnitTests(unittest.TestCase):
    def test_priorities_en_and_hinglish(self):
        self.assertEqual(
            extract_priorities('Best Samsung phone under 20000 with good camera, not refurbished'),
            ['camera'])
        self.assertIn('camera', extract_priorities(
            'Mujhe 20000 ke andar achha camera wala Samsung phone chahiye'))
        self.assertIn('battery', extract_priorities('achhi battery wala phone'))
        self.assertIn('display', extract_priorities('good display phone'))
        self.assertIn('performance', extract_priorities('smooth performance phone'))

    def test_not_refurbished_is_not_verified_new(self):
        c = extract_constraints(
            'Best Samsung phone under ₹20,000 with good camera, not refurbished')
        self.assertEqual(c['priorities'], ['camera'])
        self.assertIsNone(c['condition'])
        self.assertFalse(c['condition_strict'])
        self.assertEqual(c['excluded_conditions'], ['refurbished'])
        self.assertIn('not verified new', c['condition_label'])
        strict = extract_constraints('new only Samsung phone under 20000')
        self.assertEqual(strict['condition'], 'new')
        self.assertTrue(strict['condition_strict'])

    def test_best_pick_condition_unknown_label(self):
        products = [{'id': '1', 'name': 'Samsung Galaxy M35 Smartphone',
                     'brand': 'Samsung', 'category': 'Smartphones',
                     'price': 18999, 'currency': 'INR',
                     'specs': {'ram_gb': 8, 'storage_gb': 128,
                               'rear_camera_mp': 50}}]
        result = select_best(products, extract_constraints(
            'Samsung phone under 20000 with good camera, not refurbished'))
        pick = result['best_overall']
        self.assertEqual(pick['condition'], 'unknown')
        self.assertIn('not verified new', pick['condition_label'])
        self.assertTrue(any('not verified new' in u for u in pick['unknowns']))


class DedupeAndAccessoryUnitTests(unittest.TestCase):
    def test_colour_variants_one_slot_variant_info_kept(self):
        rows = [
            {'id': '1', 'name': 'Samsung Galaxy A35 5G Awesome Navy 8GB RAM 128GB Storage',
             'category': 'Smartphones', 'price': 19370},
            {'id': '2', 'name': 'Samsung Galaxy A35 5G Awesome Iceblue 8GB RAM 128GB Storage',
             'category': 'Smartphones', 'price': 19292},
            {'id': '3', 'name': 'Samsung Galaxy M06 5G Blazing Black 4GB RAM 64GB Storage',
             'category': 'Smartphones', 'price': 7499},
            {'id': '4', 'name': 'Samsung Galaxy M06 5G Mint Green 4GB RAM 64GB Storage',
             'category': 'Smartphones', 'price': 7499},
            {'id': '5', 'name': 'Samsung Galaxy M06 5G Mint Green 6GB RAM 128GB Storage',
             'category': 'Smartphones', 'price': 8999},
        ]
        kept = dedupe_variants(rows)
        self.assertEqual([k['id'] for k in kept], ['1', '3', '5'])
        self.assertEqual(kept[0]['variant_count'], 2)
        self.assertIn('Awesome Iceblue', kept[0]['variant_colours'])
        self.assertEqual(kept[0]['variant_options'][0]['price'], 19292)

    def test_accessory_query_and_compatibility(self):
        self.assertEqual(parse_accessory_query('iPhone 15 case'),
                         {'kind': 'case', 'device': 'iphone 15'})
        self.assertIsNone(parse_accessory_query('iPhone 13'))
        for title in ('iPhone 15 Back Cover Case Black',
                      'Case Cover Compatible for Apple iPhone 15',
                      'iPhone 15/16 Case Cover'):
            self.assertTrue(accessory_match(title, 'case', 'iphone 15'), title)
        for title in ('Apple iPhone 15 128GB Black',
                      'Back Cover for iPhone 15 Pro',
                      'Charger Case for Apple iPhone 15',
                      'Tempered Glass Screen Protector for iPhone 15'):
            self.assertFalse(accessory_match(title, 'case', 'iphone 15'), title)

    def test_placeholder_and_browse_exclusion(self):
        self.assertTrue(placeholder_price(1))
        self.assertFalse(placeholder_price(45))
        self.assertTrue(browse_exclusion(
            'Ambrane MagSafe Wireless Power Bank for iPhone 12',
            'Smartphones', 'Smartphones'))
        self.assertTrue(browse_exclusion(
            'AC Remote Holder Wall Mount', 'Appliances', 'Air Conditioners'))
        self.assertTrue(browse_exclusion(
            'Air Conditioner Remote Control', 'Appliances', 'Air Conditioners'))
        self.assertIsNone(browse_exclusion(
            'Samsung Galaxy M06 5G Smartphone', 'Smartphones', 'Smartphones'))


class StagingGapHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '', 'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        phone_specs = {'ram_gb': '8', 'storage_gb': '128'}
        rows = [
            fx(1, 'Samsung Galaxy M06 5G Blazing Black 4GB RAM 64GB Storage Smartphone', 'Smartphones', 7499, 'Samsung'),
            fx(2, 'Samsung Galaxy M06 5G Mint Green 4GB RAM 64GB Storage Smartphone', 'Smartphones', 7499, 'Samsung'),
            fx(3, 'Vivo Y25 Smartphone 4GB RAM 64GB Storage', 'Smartphones', 7499, 'Vivo'),
            fx(4, 'Redmi A4 5G Smartphone 4GB RAM 64GB Storage', 'Smartphones', 7499, 'Redmi'),
            fx(5, 'Samsung Galaxy A35 5G Awesome Navy 8GB RAM 128GB Storage Smartphone', 'Smartphones', 19370, 'Samsung', phone_specs),
            fx(6, 'Samsung Galaxy A35 5G Awesome Iceblue 8GB RAM 128GB Storage Smartphone', 'Smartphones', 19292, 'Samsung', phone_specs),
            fx(7, 'Samsung Galaxy M35 5G Smartphone 8GB RAM 128GB Storage 50 MP camera', 'Smartphones', 18999, 'Samsung', {**phone_specs, 'rear_camera_mp': '50'}),
            fx(8, 'Samsung Galaxy M36 5G Smartphone 6GB RAM 128GB Storage', 'Smartphones', 15499, 'Samsung'),
            fx(9, 'Lava Yuva Smartphone Black 4GB RAM', 'Smartphones', 1132, 'Lava'),
            fx(10, 'Lava Yuva Smartphone Blue 4GB RAM', 'Smartphones', 1132, 'Lava'),
            fx(11, 'Ambrane MagSafe Wireless Power Bank 10000mAh for iPhone 12', 'Smartphones', 1199, 'Ambrane', model='iPhone 12'),
            fx(12, 'iPhone 15 Back Cover Case Black', 'Smartphones', 242, 'CaseCo'),
            fx(13, 'Case Cover Compatible for Apple iPhone 15', 'Fashion Accessories', 299, 'CaseCo'),
            fx(14, 'Back Cover Case for iPhone 15 Pro', 'Fashion Accessories', 349, 'CaseCo'),
            fx(15, 'Charger Case for Apple iPhone 15', 'Computer Accessories', 156, 'CaseCo'),
            fx(16, 'Apple iPhone 15 128GB Storage Smartphone', 'Smartphones', 69999, 'Apple'),
            fx(17, 'AC Remote Holder Wall Mount', 'Appliances', 179, 'HolderCo'),
            fx(18, 'Air Conditioner Remote Control', 'Appliances', 339, 'RemoteCo'),
            fx(19, 'LG 1.5 Ton Split Air Conditioner', 'Appliances', 32990, 'LG'),
            fx(20, 'LG Double Door Refrigerator 260 L', 'Appliances', 24990, 'LG'),
            fx(21, 'Basmati Rice Sample Pack', 'Groceries', 1, 'GrainCo'),
            fx(22, 'Basmati Rice 1 kg', 'Groceries', 145, 'GrainCo'),
            fx(23, 'Whole Wheat Atta 5 kg', 'Groceries', 250, 'GrainCo'),
            fx(24, 'Indica Hair Colour Sachet', 'Beauty & Personal Care', 1, 'Indica'),
            fx(25, 'Herbal Shampoo 340 ml', 'Beauty & Personal Care', 199, 'HerbalCo'),
            fx(26, 'Scrub Sponge', 'Home & Kitchen', 1, 'HomeCo'),
            fx(27, 'Steel Dinner Plate Set', 'Home & Kitchen', 499, 'HomeCo'),
            fx(28, 'Shoe Liners No Show Socks Pack', 'Footwear', 149, 'SockCo'),
            fx(29, 'Nike Running Shoes Size UK 9', 'Footwear', 2999, 'Nike'),
            fx(30, 'Sheet Face Mask Pack of 3', 'Fashion Accessories', 91, 'MaskCo'),
            fx(31, 'Leather Wallet', 'Fashion Accessories', 599, 'WalletCo'),
            fx(32, 'Gadget Organizer Case Pouch', 'Headphones', 149, 'OrgCo'),
            fx(33, 'Sony Wireless Headphones Bluetooth', 'Headphones', 2990, 'Sony'),
            fx(34, 'PC Case Fan 120mm RGB', 'Sports & Fitness', 179, 'FanCo'),
            fx(35, 'Yoga Mat 6mm', 'Sports & Fitness', 499, 'YogaCo'),
            fx(36, 'Noise Smartwatch Bluetooth Calling Black', 'Smartwatches', 399, 'Noise'),
            fx(37, 'Noise Smartwatch Bluetooth Calling Blue', 'Smartwatches', 399, 'Noise'),
            fx(38, 'Fire-Boltt Smartwatch Bluetooth Calling', 'Smartwatches', 1499, 'Fire-Boltt'),
            fx(39, 'Walker Intel Atom Laptop 2GB RAM 32GB eMMC', 'Laptops', 6244, 'Walker', {'ram_gb': '2', 'cpu_name': 'Intel Atom'}),
            fx(40, 'Lenovo IdeaPad Laptop Intel Core i5 16GB RAM 512GB SSD', 'Laptops', 54990, 'Lenovo', {'ram_gb': '16', 'storage_gb': '512', 'cpu_name': 'Intel Core i5'}),
            fx(41, 'Logitech Wireless Mouse', 'Computer Accessories', 895, 'Logitech'),
        ]
        ingest(rows)
        master.migrate()
        # Simulate live stored pollution: force polluted rows into the
        # wrong stored category/type, as in the Neon catalog.
        forced = {11: ('Smartphones', 'Smartphones'),
                  12: ('Smartphones', 'Smartphones'),
                  13: ('Fashion Accessories', 'Other Fashion'),
                  17: ('Appliances', 'Air Conditioners'),
                  18: ('Appliances', 'Air Conditioners'),
                  28: ('Footwear', 'Shoes'),
                  30: ('Fashion Accessories', 'Other Fashion'),
                  32: ('Headphones', 'Earphones'),
                  34: ('Sports & Fitness', 'Fitness')}
        with transaction() as c:
            for n, (cat, typ) in forced.items():
                cid = master.q(c, 'SELECT id FROM categories WHERE name=?',
                               (cat,)).fetchone()[0]
                sub = master.q(
                    c, 'SELECT id FROM subcategories WHERE category_id=? LIMIT 1',
                    (cid,)).fetchone()[0]
                master.q(c, 'UPDATE product_classifications SET category_id=?,'
                            'subcategory_id=?,product_type=?,product_type_key=? '
                            'WHERE product_id=?',
                         (cid, sub, typ, typ.casefold(), f'{n:024x}'))
        master.clear_cache()
        cls.client = TestClient(app, headers={'X-ShopSmart-Guest': 'b' * 64})
        cls.client.__enter__()
        cls.limit = patch('backend.main.guest_limit'); cls.limit.start()

    @classmethod
    def tearDownClass(cls):
        cls.limit.stop(); cls.client.__exit__(None, None, None)
        cls.env.stop(); cls.tmp.cleanup()

    def browse(self, category, **params):
        r = self.client.get('/api/products/search',
                            params={'category': category, 'limit': 50, **params})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def chat(self, message):
        r = self.client.post('/api/chat', json={'message': message})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    # --- CORS ---
    def test_cors_preflight_production_and_staging(self):
        for origin in ('https://shopsmartai-app.vercel.app',):
            r = self.client.options('/api/chat', headers={
                'Origin': origin,
                'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'content-type,x-shopsmart-guest'})
            self.assertEqual(r.status_code, 200, (origin, r.text))
            self.assertEqual(r.headers.get('access-control-allow-origin'), origin)
        evil = self.client.options('/api/chat', headers={
            'Origin': 'https://evil.example',
            'Access-Control-Request-Method': 'POST'})
        self.assertNotEqual(
            evil.headers.get('access-control-allow-origin'),
            'https://evil.example')

    # --- duplicate variants ---
    def test_smartphones_browse_dedupes_colour_variants(self):
        data = self.browse('Smartphones', max_price=10000)
        names = [p['name'] for p in data['items']]
        self.assertEqual(len([n for n in names if 'Galaxy M06' in n]), 1, names)
        m06 = next(p for p in data['items'] if 'Galaxy M06' in p['name'])
        self.assertEqual(m06.get('variant_count'), 2)
        self.assertTrue(m06.get('variant_colours'))
        self.assertEqual(len([n for n in names if 'Lava' in n]), 1, names)
        self.assertNotIn('Ambrane MagSafe Wireless Power Bank 10000mAh for iPhone 12', names)
        self.assertFalse(any('Back Cover Case' in n for n in names), names)

    # --- accessory retrieval ---
    def test_iphone15_case_chat_returns_cases_never_phone(self):
        d = self.chat('iPhone 15 case')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertTrue(any('Back Cover Case' in n for n in names), names)
        self.assertTrue(any('Compatible for Apple iPhone 15' in n for n in names), names)
        self.assertFalse(any('128GB Storage Smartphone' in n for n in names), names)
        self.assertFalse(any('Charger Case' in n for n in names), names)
        self.assertFalse(any('iPhone 15 Pro' in n for n in names), names)

    def test_iphone15_case_search_api(self):
        r = self.client.get('/api/products/search', params={'q': 'iPhone 15 case'})
        names = [p['name'] for p in r.json()['items']]
        self.assertTrue(any('Back Cover' in n for n in names), names)
        self.assertFalse(any('Smartphone' in n and 'Case' not in n for n in names), names)

    # --- camera priority + condition + dedupe in chat ---
    def test_samsung_good_camera_chat(self):
        d = self.chat('Best Samsung phone under 20000 with good camera, not refurbished')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertEqual(len([n for n in names if 'Galaxy A35' in n]), 1, names)
        criteria = d['preferences']['criteria']
        self.assertIn('camera', criteria.get('priorities') or [])
        self.assertIn('camera', d['preferences'].get('priorities') or [])
        self.assertIn('camera', d['best_picks']['constraints']['priorities'])
        self.assertIsNone(d['best_picks']['constraints']['condition'])
        self.assertIn('not verified new',
                      d['best_picks']['constraints']['condition_label'])
        pick = d['best_picks']['best_overall']
        self.assertEqual(pick['condition'], 'unknown')
        self.assertIn('not verified new', pick['condition_label'])
        blob = ' '.join(p.get('reason') or '' for p in d['products']).casefold()
        self.assertIn('camera priority', blob)
        chips = [c for comp in d['ui_plan']['components']
                 if comp['type'] == 'filter_chips'
                 for c in comp.get('chips') or []]
        self.assertIn('Camera priority', chips)

    def test_hinglish_camera_priority_chat(self):
        d = self.chat('Mujhe 20000 ke andar achha camera wala Samsung phone chahiye')
        self.assertTrue(d['products'], d)
        self.assertIn('camera',
                      d['preferences']['criteria'].get('priorities') or [])
        self.assertIn('camera', d['best_picks']['constraints']['priorities'])

    # --- category browse pollution ---
    def test_appliances_browse_excludes_remote_accessories(self):
        names = [p['name'] for p in self.browse('Appliances')['items']]
        self.assertNotIn('AC Remote Holder Wall Mount', names)
        self.assertNotIn('Air Conditioner Remote Control', names)
        self.assertTrue(any('Air Conditioner' in n and 'Remote' not in n
                            for n in names), names)

    def test_placeholder_prices_demoted_not_headlining(self):
        for category, placeholder in (
                ('Groceries', 'Basmati Rice Sample Pack'),
                ('Beauty & Personal Care', 'Indica Hair Colour Sachet'),
                ('Home & Kitchen', 'Scrub Sponge')):
            items = self.browse(category)['items']
            names = [p['name'] for p in items]
            self.assertIn(placeholder, names, (category, names))
            self.assertNotEqual(names[0], placeholder, (category, names))
            row = next(p for p in items if p['name'] == placeholder)
            self.assertTrue(row['placeholder_price'])
            self.assertTrue(any('Placeholder' in f
                                for f in row.get('data_quality_flags') or []))

    def test_misc_browse_pollution_excluded(self):
        cases = [('Footwear', 'Shoe Liners No Show Socks Pack'),
                 ('Fashion Accessories', 'Sheet Face Mask Pack of 3'),
                 ('Headphones', 'Gadget Organizer Case Pouch'),
                 ('Sports & Fitness', 'PC Case Fan 120mm RGB')]
        for category, polluted in cases:
            names = [p['name'] for p in self.browse(category)['items']]
            self.assertNotIn(polluted, names, (category, names))
            self.assertTrue(names, category)

    def test_smartwatch_duplicate_pair_deduped(self):
        names = [p['name'] for p in self.browse('Smartwatches')['items']]
        self.assertEqual(len([n for n in names if n.startswith('Noise')]), 1, names)

    def test_obsolete_atom_laptop_demoted_in_default_browse(self):
        names = [p['name'] for p in self.browse('Laptops')['items']]
        self.assertIn('Walker Intel Atom Laptop 2GB RAM 32GB eMMC', names)
        self.assertNotEqual(names[0], 'Walker Intel Atom Laptop 2GB RAM 32GB eMMC')
        priced = [p['name'] for p in self.browse('Laptops', sort='price_asc')['items']]
        self.assertEqual(priced[0], 'Walker Intel Atom Laptop 2GB RAM 32GB eMMC')

    def test_browse_total_is_strict_count(self):
        data = self.browse('Appliances')
        self.assertEqual(data['total'], len(data['items']))
        self.assertEqual(master.count_matches(
            {'category': 'Appliances', 'currency': 'INR'}), data['total'])

    def test_power_bank_model_pollution_flagged(self):
        r = self.client.get('/api/products/search', params={'q': 'power bank'})
        items = [p for p in r.json()['items'] if 'Ambrane' in p['name']]
        self.assertTrue(items, r.json())
        self.assertTrue(any('compatible device' in f
                            for f in items[0].get('data_quality_flags') or []),
                        items[0])


if __name__ == '__main__':
    unittest.main()
