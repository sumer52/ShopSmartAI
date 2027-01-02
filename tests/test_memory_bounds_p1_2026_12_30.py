"""Memory-bound hotfix for the staging P1 crash loop (2026-12-30).

PR #12 (1800s TTLs + identity flags + derived LRU) went live 22:59 IST
and crash-looped the free 512MB Render instance 23:00-23:10: restarts
every 1-2 min, health 200/502, chats 502, q=laptop 14.5s. Prewarm
retained two annotated pools (Laptops 17,031 + q=laptop 15,713 rows)
plus browse/sorted/recommend entries; synthetic profiling put one
annotated 17k with-attrs pool at ~2.9KB/row of row data plus
~5.1KB/row retained annotation, mostly title-keyed classifier lru
caches (token frozensets, primary-identity tuples) and _attr_items.
Live mitigation was env only (SHOPSMART_WARM_CACHE=0,
SHOPSMART_DERIVED_POOL_MAX_ROWS=0, deploy dep-dcqk496c6qcc73aiek4g),
after which staging stabilised (health 200, cache empty, chats
correct but cold-slow).

Covered here: safe code defaults (pool/derived/browse/sorted/facet
caps, classifier/search lru caps, one-pool prewarm behind an RSS
guard, TTLs still 1800), compact identity flags (shared near key,
shared empty protector set, lazy accessory sub-type), oversize pools
served uncached, and correct behaviour with warm cache and derived
pool both disabled (the live env mitigation).
"""
import os
import tempfile
import unittest
from unittest.mock import patch

from backend.catalog import ingest
from backend import identity, master, product_search
from backend.identity import row_identity_flags
from backend.shopping import shopping_chat


def fx(n, name, cat, price, brand='', specs=None, **extra):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                **{'rating': None, **extra})


class MemoryBoundDefaultsTests(unittest.TestCase):
    def test_pool_and_derived_defaults_and_env(self):
        envs = ('SHOPSMART_POOL_MAX_ENTRIES', 'SHOPSMART_POOL_MAX_ROWS',
                'SHOPSMART_DERIVED_POOL_MAX_ENTRIES',
                'SHOPSMART_DERIVED_POOL_MAX_ROWS')
        with patch.dict(os.environ, {}, clear=False):
            for env in envs:
                os.environ.pop(env, None)
            # Entry caps raised 2026-12-31 (pool 2->6, derived 2->4);
            # the memory-bounding row caps are unchanged.
            self.assertEqual(master._pool_limits(), (6, 20000))
            self.assertEqual(master._derived_limits(), (4, 12000))
            # TTLs unchanged by the hotfix.
            self.assertEqual(master._pool_ttl(), 1800)
            self.assertEqual(master._cache_ttl(), 1800)
        with patch.dict(os.environ, {
                'SHOPSMART_POOL_MAX_ENTRIES': '4',
                'SHOPSMART_POOL_MAX_ROWS': '60000',
                'SHOPSMART_DERIVED_POOL_MAX_ENTRIES': '6',
                'SHOPSMART_DERIVED_POOL_MAX_ROWS': '30000'}):
            self.assertEqual(master._pool_limits(), (4, 60000))
            self.assertEqual(master._derived_limits(), (6, 30000))
        # The live env mitigation values remain valid (0 disables).
        with patch.dict(os.environ, {
                'SHOPSMART_POOL_MAX_ROWS': '0',
                'SHOPSMART_DERIVED_POOL_MAX_ROWS': '0'}):
            self.assertEqual(master._pool_limits()[1], 0)
            self.assertEqual(master._derived_limits()[1], 0)
        with patch.dict(os.environ, {'SHOPSMART_POOL_MAX_ROWS': 'junk'}):
            self.assertEqual(master._pool_limits(), (6, 20000))

    def test_classifier_and_search_caches_capped(self):
        self.assertLessEqual(identity._token_set.cache_info().maxsize, 1024)
        for fn in (identity._accessory_evidence_cached, identity.variant_key,
                   identity._near_key_from_variant,
                   identity._primary_identity_cached,
                   identity.browse_exclusion, identity.accessory_subtype,
                   identity.protector_subtypes, identity.accessory_match):
            self.assertLessEqual(fn.cache_info().maxsize, 4096, fn)
        self.assertLessEqual(
            product_search._words_cached.cache_info().maxsize, 4096)

    def test_flags_compact_and_lazy_accessory(self):
        flags = row_identity_flags(
            'HP Pavilion 15 Laptop Intel Core i5 16GB RAM 512GB SSD',
            'Laptops', 'Laptops')
        # Near key shares the variant-key object when nothing was
        # stripped (no duplicate ~200B string per pool row).
        self.assertIs(flags[7], flags[6])
        # Device rows: accessory sub-type stays lazily pending and the
        # empty protector set is the shared constant.
        self.assertIs(flags[8], identity._SUBTYPE_PENDING)
        self.assertIs(flags[9], identity._EMPTY_PROTECTORS)
        other = row_identity_flags(
            'Dell Inspiron 14 Laptop Intel Core i7 16GB RAM 1TB SSD',
            'Laptops', 'Laptops')
        self.assertIs(other[9], flags[9])
        # Accessory rows still carry the exact eager sub-type.
        case = row_identity_flags('Back Cover Case for iPhone 15 Silicone',
                                  'Fashion Accessories',
                                  'Device Accessories')
        self.assertEqual(case[8], 'case')
        # Exclusion reasons are interned/shared across rows.
        a = row_identity_flags('Lakme Absolute Matte Lip Colour Crimson',
                               'Footwear', 'Shoes')
        b = row_identity_flags('Maybelline Fit Me Matte Lipstick Red',
                               'Footwear', 'Shoes')
        if a[3] and b[3]:
            self.assertIs(a[3], b[3])


class MemoryBoundCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '',
            'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        rows = [
            fx(1, 'ZedGear Silicone Back Cover Case for iPhone 15',
               'Fashion Accessories', 129, 'ZedGear'),
            fx(2, 'Tempered Glass Screen Protector for iPhone 15',
               'Fashion Accessories', 149, 'GlassCo'),
            fx(3, 'Apple iPhone 15 128GB Storage Smartphone',
               'Smartphones', 69999, 'Apple'),
            fx(4, 'Samsung Galaxy M35 Smartphone 8GB RAM 128GB Storage '
                  'Black', 'Smartphones', 16999, 'Samsung',
               {'ram_gb': '8', 'storage_gb': '128'}),
        ]
        brands = [('HP', 'Pavilion'), ('Dell', 'Inspiron'),
                  ('Lenovo', 'IdeaPad'), ('Asus', 'Vivobook')]
        for i in range(300):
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

    def test_light_rows_have_no_retained_attr_items_or_specs(self):
        rows = master.light_matches(
            {'category': 'Laptops', 'currency': 'INR'}, with_attrs=True)
        self.assertEqual(len(rows), 300)
        for r in rows[:5]:
            self.assertNotIn('_attr_items', r)
            self.assertEqual(r['specs'], {})
            self.assertIn('_identity', r)
            self.assertTrue(r['attributes'])
        # Facets still aggregate exactly without retained attr items.
        f = master.facets({'category': 'Laptops', 'currency': 'INR'})
        self.assertEqual(f['count'], 300)

    def test_oversize_pool_served_uncached(self):
        with patch.dict(os.environ, {'SHOPSMART_POOL_MAX_ROWS': '10'}):
            rows = master.light_matches(
                {'category': 'Laptops', 'currency': 'INR'},
                with_attrs=True)
            self.assertEqual(len(rows), 300)
            stats = master.cache_stats()
            self.assertEqual(stats['pool_entries'], 0)
            self.assertEqual(stats['pool_rows'], 0)
            # Repeat still correct (recomputed, not stale/crashed).
            rows = master.light_matches(
                {'category': 'Laptops', 'currency': 'INR'},
                with_attrs=True)
            self.assertEqual(len(rows), 300)

    def test_pool_entry_cap_evicts_instead_of_growing(self):
        with patch.dict(os.environ, {'SHOPSMART_POOL_MAX_ENTRIES': '1',
                                     'SHOPSMART_POOL_MAX_ROWS': '20000'}):
            master.light_matches({'category': 'Laptops',
                                  'currency': 'INR'}, with_attrs=True)
            master.light_matches({'category': 'Smartphones',
                                  'currency': 'INR'}, with_attrs=True)
            stats = master.cache_stats()
            self.assertLessEqual(stats['pool_entries'], 1)
            self.assertLessEqual(stats['pool_rows'], 20000)

    def test_browse_entry_cap_env(self):
        with patch.dict(os.environ, {'SHOPSMART_BROWSE_MAX_ENTRIES': '1'}):
            master._strict_browse_rows(
                {'category': 'Laptops', 'currency': 'INR'}, 'recommended')
            master._strict_browse_rows(
                {'category': 'Smartphones', 'currency': 'INR'},
                'recommended')
            self.assertLessEqual(master.cache_stats()['browse_entries'], 1)

    def test_warm_off_and_derived_off_behaviour_correct(self):
        # The live P1 env mitigation: no prewarm, no derived LRU.
        with patch.dict(os.environ, {
                'SHOPSMART_WARM_CACHE': '0',
                'SHOPSMART_DERIVED_POOL_MAX_ROWS': '0'}):
            master._warm_started[0] = False
            self.assertFalse(master.warm_cache_async())
            rows, total = master.paginated(
                {'q': 'laptop', 'currency': 'INR'}, 1, 24)
            self.assertEqual(total, 300)
            self.assertIn('Laptop', rows[0]['name'])
            d = shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
            names = [p['name'] for p in d['products']]
            self.assertTrue(names, d)
            self.assertFalse(any(n.startswith('HP ') for n in names), names)
            d = shopping_chat('Dell nahi chahiye, laptop dikhao under 45000')
            names = [p['name'] for p in d['products']]
            self.assertTrue(names, d)
            self.assertFalse(any(n.startswith('Dell ') for n in names),
                             names)
            d = shopping_chat('iPhone 15 case')
            names = [p['name'] for p in d['products']]
            self.assertTrue(names, d)
            self.assertIn('Case', names[0])
            self.assertNotIn('Protector', names[0])
            stats = master.cache_stats()
            self.assertEqual(stats['derived_pool_entries'], 0)
            self.assertEqual(stats['derived_pool_rows'], 0)
            self.assertLessEqual(stats['pool_rows'], 20000)

    def test_prewarm_default_one_pool_and_rss_guard(self):
        steps = master._warm_cache_now(
            cats=[{'name': 'Laptops', 'count': 17031}])
        self.assertEqual(steps, ['facets:Laptops', 'facets-type:Laptops', 'browse:Laptops'])
        stats = master.cache_stats()
        self.assertLessEqual(stats['pool_entries'], 2)
        self.assertLessEqual(stats['pool_rows'], 20000)
        # RSS guard: a 1MB ceiling skips every step, never crashes.
        master.clear_cache()
        with patch.dict(os.environ, {'SHOPSMART_WARM_MAX_RSS_MB': '1'}):
            if master._rss_mb() is not None:
                self.assertEqual(master._warm_cache_now(
                    cats=[{'name': 'Laptops', 'count': 17031}]), [])
                self.assertEqual(master.cache_stats()['pool_rows'], 0)


if __name__ == '__main__':
    unittest.main()
