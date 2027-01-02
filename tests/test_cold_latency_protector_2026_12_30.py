"""Cold-latency pool reuse + lens/screen protector granularity.

Staging PR #9: cold distinct laptop query 7.84s, HP chat 13.7s on
Render free instance, warm fast. Local synthetic profile
(scripts/perf_profile.py, 17k laptops) before this pass: cold HP
chat 5.24s, sequential distinct Dell chat 2.17s, first chat after
old prewarm 3.32s. Fixes covered here: superset pool derivation
(distinct budget/brand/product_type scopes reuse the cached base
pool exactly), with-attrs pool serving light requests, category
facets aggregated from the shared pool (SQL-equivalent), strict
browse derivation, deferred scoring explanations, broader startup
prewarm, and screen-vs-lens protector sub-types (exact filter when
exact rows exist, combo ranked between pure exact and opposite).
"""
import os
import tempfile
import unittest
from unittest.mock import patch

from backend.catalog import ingest
from backend import master
from backend.identity import (
    accessory_match, accessory_mismatch_label, accessory_subtype,
    accessory_subtype_rank, filter_exact_accessory,
    parse_accessory_query, protector_subtypes)
from backend.shopping import shopping_chat


def fx(n, name, cat, price, brand='', specs=None, **extra):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                **{'rating': None, **extra})


SCREEN = 'Tempered Glass Screen Protector for iPhone 15'
LENS = 'Camera Lens Protector Case Cover for iPhone 15'
COMBO = 'Screen Protector + Camera Lens Protector for iPhone 15'
CASE = 'ZedGear Silicone Back Cover Case for iPhone 15'


class ProtectorGranularityUnitTests(unittest.TestCase):
    def test_parse_kinds(self):
        self.assertEqual(parse_accessory_query('iPhone 15 screen protector'),
                         {'kind': 'screen_protector', 'device': 'iphone 15'})
        self.assertEqual(parse_accessory_query('iPhone 15 lens protector'),
                         {'kind': 'lens_protector', 'device': 'iphone 15'})
        self.assertEqual(
            parse_accessory_query('iPhone 15 camera lens protector')['kind'],
            'lens_protector')
        self.assertEqual(
            parse_accessory_query('iPhone 15 tempered glass')['kind'],
            'screen_protector')
        self.assertEqual(
            parse_accessory_query('iPhone 15 screen guard')['kind'],
            'screen_protector')

    def test_subtypes_and_rank_tiers(self):
        self.assertEqual(accessory_subtype(SCREEN), 'screen_protector')
        self.assertEqual(accessory_subtype(LENS), 'lens_protector')
        self.assertEqual(accessory_subtype(
            'Camera Lens Glass Protector for iPhone 15'), 'lens_protector')
        self.assertEqual(protector_subtypes(COMBO),
                         frozenset({'screen_protector', 'lens_protector'}))
        # Screen query: pure screen < combo < pure lens < case bundle.
        self.assertEqual(accessory_subtype_rank(SCREEN, 'screen_protector'), 0)
        self.assertEqual(accessory_subtype_rank(COMBO, 'screen_protector'), 1)
        self.assertEqual(accessory_subtype_rank(LENS, 'screen_protector'), 2)
        # Lens query: symmetric.
        self.assertEqual(accessory_subtype_rank(LENS, 'lens_protector'), 0)
        self.assertEqual(accessory_subtype_rank(COMBO, 'lens_protector'), 1)
        self.assertEqual(accessory_subtype_rank(SCREEN, 'lens_protector'), 2)
        # Case bundle including a protector is a case, not a protector.
        bundle = 'Back Cover Case with Tempered Glass for iPhone 15'
        self.assertEqual(accessory_subtype(bundle), 'case')
        self.assertEqual(accessory_subtype_rank(bundle, 'screen_protector'), 3)
        self.assertEqual(accessory_subtype_rank(bundle, 'case'), 0)

    def test_exact_filter_and_labels(self):
        rows = [{'name': LENS}, {'name': SCREEN}, {'name': COMBO},
                {'name': CASE}]
        self.assertEqual(
            [r['name'] for r in filter_exact_accessory(rows, 'screen_protector')],
            [SCREEN, COMBO])
        self.assertEqual(
            [r['name'] for r in filter_exact_accessory(rows, 'lens_protector')],
            [LENS, COMBO])
        # No exact row: near accessory stays for honest labelling.
        self.assertEqual(filter_exact_accessory(rows[:1], 'screen_protector'),
                         rows[:1])
        self.assertIn('lens protector',
                      accessory_mismatch_label(LENS, 'screen_protector'))
        self.assertIn('screen protector',
                      accessory_mismatch_label(SCREEN, 'lens_protector'))

    def test_accessory_match_split(self):
        self.assertTrue(accessory_match(SCREEN, 'screen_protector', 'iphone 15'))
        self.assertFalse(accessory_match(LENS, 'screen_protector', 'iphone 15'))
        self.assertTrue(accessory_match(LENS, 'lens_protector', 'iphone 15'))
        self.assertFalse(accessory_match(SCREEN, 'lens_protector', 'iphone 15'))


class ColdLatencyCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '',
            'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        rows = [
            fx(1, SCREEN, 'Fashion Accessories', 149, 'GlassCo'),
            fx(2, LENS, 'Fashion Accessories', 99, 'LensCo'),
            fx(3, COMBO, 'Fashion Accessories', 199, 'ComboCo'),
            fx(4, CASE, 'Fashion Accessories', 129, 'ZedGear'),
            fx(5, 'Apple iPhone 15 128GB Storage Smartphone',
               'Smartphones', 69999, 'Apple'),
            # Brandless laptop: SQL brand NOT IN drops NULL-brand rows;
            # pool derivation must match exactly.
            fx(6, 'Generic Notebook Laptop Intel Core i5 16GB RAM '
                  '512GB SSD 15.6 inch Windows 11', 'Laptops', 40000, ''),
        ]
        brands = [('HP', 'Pavilion'), ('Dell', 'Inspiron'),
                  ('Lenovo', 'IdeaPad'), ('Asus', 'Vivobook')]
        for i in range(1200):
            brand, model = brands[i % len(brands)]
            rows.append(fx(
                100 + i,
                f'{brand} {model} {1000 + i} Laptop Intel Core i5 '
                f'16GB RAM 512GB SSD 15.6 inch Windows 11 Silver',
                'Laptops', 29990 + (i * 37) % 60000, brand,
                {'ram_gb': '16', 'storage_gb': '512'},
                rating=4.0 if i % 3 else None))
        ingest(rows)
        master.migrate()
        master.clear_cache()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def setUp(self):
        master.clear_cache()

    def test_screen_vs_lens_search_and_chat_exact(self):
        rows, total = master.paginated(
            {'q': 'iPhone 15 screen protector', 'currency': 'INR'}, 1, 24)
        names = [r['name'] for r in rows]
        self.assertEqual(total, 2, names)  # pure screen + combo
        self.assertEqual(names[0], SCREEN)
        self.assertNotIn(LENS, names)
        rows, total = master.paginated(
            {'q': 'iPhone 15 lens protector', 'currency': 'INR'}, 1, 24)
        names = [r['name'] for r in rows]
        self.assertEqual(total, 2, names)
        self.assertEqual(names[0], LENS)
        self.assertNotIn(SCREEN, names)
        for query, first, absent in (
                ('iPhone 15 screen protector', SCREEN, LENS),
                ('iPhone 15 lens protector', LENS, SCREEN)):
            d = shopping_chat(query)
            names = [p['name'] for p in d['products']]
            self.assertTrue(names, d)
            self.assertEqual(names[0], first, names)
            self.assertNotIn(absent, names)

    def test_distinct_scope_derivation_matches_cold(self):
        scope = {'category': 'Laptops', 'currency': 'INR',
                 'exclude_brands': ['HP'], 'max_price': 60000}
        cold_top, cold_count = master.recommend(scope)
        master.clear_cache()
        # Warm only the base pool, then the distinct scope derives.
        master.light_matches({'category': 'Laptops', 'currency': 'INR'},
                             with_attrs=True)
        top, count = master.recommend(scope)
        self.assertEqual(count, cold_count)
        self.assertEqual([p['id'] for p in top],
                         [p['id'] for p in cold_top])
        self.assertTrue(all(not p['name'].startswith('HP ') for p in top))
        # Brandless row dropped by exclude_brands in both paths.
        self.assertFalse(any(p['name'].startswith('Generic')
                             for p in top))
        # Displayed rows still carry deferred explanations.
        self.assertTrue(top[0].get('reason'))
        self.assertIn('value', top[0]['score_breakdown'])

    def test_pool_facets_match_sql_facets(self):
        for scope in ({'category': 'Laptops', 'currency': 'INR'},
                      {'category': 'Laptops', 'currency': 'INR',
                       'max_price': 60000},
                      {'category': 'Laptops', 'currency': 'INR',
                       'product_type': 'Laptops',
                       'exclude_brands': ['HP']}):
            pool = master._pool_facets(scope)
            sql = master._sql_facets(scope)
            for key in ('count', 'stored_count', 'brands',
                        'product_types', 'price_ranges', 'rating_range'):
                self.assertEqual(pool[key], sql[key], (scope, key))
            self.assertEqual(
                [(f['id'], f['values'], f['coverage'], f['range'])
                 for f in pool['attributes']],
                [(f['id'], f['values'], f['coverage'], f['range'])
                 for f in sql['attributes']], scope)

    def test_strict_browse_derivation_matches_cold(self):
        scope = {'category': 'Laptops', 'currency': 'INR',
                 'exclude_brands': ['Dell'], 'max_price': 50000}
        cold = master._strict_browse_rows(scope, 'recommended')
        master.clear_cache()
        master.light_matches({'category': 'Laptops', 'currency': 'INR'},
                             with_attrs=True)
        derived = master._strict_browse_rows(scope, 'recommended')
        self.assertEqual([r['id'] for r in derived],
                         [r['id'] for r in cold])

    def test_with_attrs_pool_serves_light_and_q_search(self):
        master.light_matches({'q': 'laptop', 'currency': 'INR'},
                             with_attrs=True)
        rows, total = master.paginated(
            {'q': 'laptop', 'currency': 'INR'}, 1, 24)
        self.assertEqual(total, 1201)
        self.assertIn('Laptop', rows[0]['name'])
        # No second pool entry was fetched for the light shape.
        self.assertEqual(master.cache_stats()['pool_entries'], 1)

    def test_prewarm_populates_bounded_pools(self):
        # P1 hotfix default: one pool only (largest-category facets +
        # browse); the q=laptop/search/recommend steps that retained a
        # second annotated pool are opt-in via SHOPSMART_WARM_FULL=1.
        steps = master._warm_cache_now()
        self.assertEqual(steps, ['facets:Laptops', 'facets-type:Laptops', 'browse:Laptops'])
        stats = master.cache_stats()
        self.assertLessEqual(stats['pool_entries'], 2)
        self.assertLessEqual(stats['pool_rows'], 20000)
        with patch.dict(os.environ, {'SHOPSMART_WARM_FULL': '1'}):
            steps = master._warm_cache_now()
        self.assertIn('pool:q=laptop', steps)
        self.assertIn('search:q=laptop', steps)
        stats = master.cache_stats()
        self.assertLessEqual(stats['pool_entries'], 2)
        self.assertLessEqual(stats['pool_rows'], 20000)
        # First distinct chat after prewarm is correct.
        d = shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertFalse(any(n.startswith('HP ') for n in names), names)


if __name__ == '__main__':
    unittest.main()
