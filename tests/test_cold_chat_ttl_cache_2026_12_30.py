"""Cold-chat TTL + caching pass (2026-12-30, free Render, no upgrade).

Live PR #11: HP cold distinct chat 8.88s, Dell distinct 6.19s,
prewarmed q=laptop 0.29s, pool TTL 180s so prewarm expired ~3min
after deploy; ~4 uncached Python passes over thousands of rows per
chat (slider facets, count, recommend scoring, refinement facets).

Covered here: long env-configurable TTL defaults, bounded LRU
derived-pool caching with exact filter semantics (brand / brands /
exclude_brands incl. NULL-brand rows / budget bounds / product_type),
identity flags precomputed on pool rows matching the classifiers
they replace, count-only dedupe equivalence, generation-bump
invalidation on import, and no internal flag leakage into chat
products.
"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from backend.catalog import ingest
from backend import master
from backend.identity import (
    accessory_evidence, accessory_subtype, browse_exclusion,
    browse_exclusion_for_row, dedupe_variant_count, dedupe_variants,
    filter_exact_accessory, protector_subtypes, row_identity_flags,
    variant_key, _near_key_from_variant)
from backend.shopping import shopping_chat


def fx(n, name, cat, price, brand='', specs=None, **extra):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs=specs or {},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                **{'rating': None, **extra})


class TtlDefaultsTests(unittest.TestCase):
    def test_defaults_and_env_overrides(self):
        with patch.dict(os.environ, {}, clear=False):
            for env in ('SHOPSMART_POOL_TTL_S', 'SHOPSMART_CACHE_TTL_S',
                        'SHOPSMART_RANK_TTL_S', 'SHOPSMART_COUNT_TTL_S'):
                os.environ.pop(env, None)
            self.assertEqual(master._pool_ttl(), 1800)
            self.assertEqual(master._cache_ttl(), 1800)
            self.assertEqual(master._rank_ttl(), 900)
            self.assertEqual(master._count_ttl(), 1800)
        with patch.dict(os.environ, {'SHOPSMART_POOL_TTL_S': '60'}):
            self.assertEqual(master._pool_ttl(), 60)
            # Count follows the pool knob unless set explicitly.
            self.assertEqual(master._count_ttl(), 60)
        with patch.dict(os.environ, {'SHOPSMART_POOL_TTL_S': '60',
                                     'SHOPSMART_COUNT_TTL_S': '30',
                                     'SHOPSMART_RANK_TTL_S': '45',
                                     'SHOPSMART_CACHE_TTL_S': '90'}):
            self.assertEqual(master._count_ttl(), 30)
            self.assertEqual(master._rank_ttl(), 45)
            self.assertEqual(master._cache_ttl(), 90)
        with patch.dict(os.environ, {'SHOPSMART_POOL_TTL_S': 'junk'}):
            self.assertEqual(master._pool_ttl(), 1800)


class IdentityFlagUnitTests(unittest.TestCase):
    ROWS = [
        ('HP Pavilion 15 Laptop Intel Core i5 16GB RAM 512GB SSD',
         'Laptops', 'Laptops'),
        ('Laptop Sleeve Bag for HP Pavilion 15', 'Laptops', 'Laptops'),
        ('Lakme Absolute Matte Lip Colour Crimson', 'Footwear', 'Shoes'),
        ('Back Cover Case for iPhone 15 Silicone', 'Smartphones',
         'Smartphones'),
        ('Tempered Glass Screen Protector for iPhone 15',
         'Fashion Accessories', 'Device Accessories'),
        ('Screen Protector + Camera Lens Protector for iPhone 15',
         'Fashion Accessories', 'Device Accessories'),
        ('Samsung Galaxy M35 Smartphone 8GB RAM 128GB Storage Black',
         'Smartphones', 'Smartphones'),
        ('Generic Notebook Laptop Intel Core i3 8GB RAM', 'Laptops',
         'Laptops'),
    ]

    def test_flags_match_classifiers(self):
        for name, cat, typ in self.ROWS:
            flags = row_identity_flags(name, cat, typ)
            self.assertEqual(flags[3], browse_exclusion(name, cat, typ),
                             name)
            self.assertEqual(flags[4], bool(accessory_evidence(name)),
                             name)
            self.assertEqual(
                flags[5],
                bool(accessory_evidence(name, None, typ)), name)
            self.assertEqual(flags[6], variant_key(name), name)
            self.assertEqual(flags[7],
                             _near_key_from_variant(variant_key(name)),
                             name)
            if flags[4] or flags[5]:
                self.assertEqual(flags[8], accessory_subtype(name), name)
                self.assertEqual(flags[9], protector_subtypes(name), name)
            row = {'name': name, 'category': cat, 'product_type': typ,
                   '_identity': flags}
            self.assertEqual(browse_exclusion_for_row(row, cat),
                             flags[3], name)
            # A different requested category falls back to the exact
            # classifier (primary identity is category-aware).
            self.assertEqual(
                browse_exclusion_for_row(row, 'Smartphones'),
                browse_exclusion(name, 'Smartphones', typ), name)

    def test_filter_exact_with_flags_matches_without(self):
        names = ['Tempered Glass Screen Protector for iPhone 15',
                 'Camera Lens Protector Case Cover for iPhone 15',
                 'Screen Protector + Camera Lens Protector for iPhone 15',
                 'Back Cover Case for iPhone 15',
                 'Apple iPhone 15 128GB Storage Smartphone']
        plain = [{'name': n} for n in names]
        flagged = [{'name': n, 'category': 'Fashion Accessories',
                    'product_type': 'Device Accessories',
                    '_identity': row_identity_flags(
                        n, 'Fashion Accessories', 'Device Accessories')}
                   for n in names]
        for kind in ('screen_protector', 'lens_protector', 'case'):
            self.assertEqual(
                [r['name'] for r in filter_exact_accessory(flagged, kind)],
                [r['name'] for r in filter_exact_accessory(plain, kind)],
                kind)

    def test_dedupe_count_matches_dedupe(self):
        def row(name, price=1000, brand='Lava', specs=None, cat='Phones'):
            r = {'name': name, 'price': price, 'brand': brand,
                 'category': cat, 'currency': 'INR',
                 'attributes': {k: {'value': v}
                                for k, v in (specs or {}).items()},
                 'specs': {}}
            r['_identity'] = row_identity_flags(name, cat, cat)
            return r
        rows = [
            row('Lava A2 Dark Blue Keypad Phone Dual SIM', 1132,
                specs={'ram_gb': '4'}),
            row('Lava A2 Blue Keypad Phone Dual SIM', 1132),
            row('Lava A2 Smartphone Dark Blue', 1130),
            row('Lava A3 Keypad Phone Dual SIM Black', 1099),
            row('HP Pavilion 15 Laptop Silver', 50000, 'HP',
                {'ram_gb': '16', 'storage_gb': '512'}, 'Laptops'),
            row('HP Pavilion 15 Laptop Black', 50100, 'HP',
                {'ram_gb': '16', 'storage_gb': '512'}, 'Laptops'),
            row('HP Pavilion 15 Laptop Grey', 70000, 'HP',
                {'ram_gb': '32', 'storage_gb': '512'}, 'Laptops'),
            row('No Model Words Here', 100, ''),
            row('No Model Words Here', 100, ''),
        ]
        self.assertEqual(dedupe_variant_count(rows),
                         len(dedupe_variants(rows)))
        # Without precomputed flags/signatures the count is the same.
        plain = [{k: v for k, v in r.items()
                  if k not in ('_identity', '_spec_sig')} for r in rows]
        self.assertEqual(dedupe_variant_count(plain),
                         len(dedupe_variants(plain)))


class ColdChatCacheCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'DATABASE_URL': '',
            'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'GROQ_API_KEY': '', 'TAVILY_API_KEY': ''})
        cls.env.start()
        rows = [
            # Brandless laptop: SQL brand IN/NOT IN drops NULL-brand
            # rows; derived-pool filtering must match exactly.
            fx(6, 'Generic Notebook Laptop Intel Core i5 16GB RAM '
                  '512GB SSD 15.6 inch Windows 11', 'Laptops', 40000, ''),
            fx(7, 'Laptop Sleeve Bag for HP Pavilion', 'Laptops', 999,
               'CaseCo'),
        ]
        brands = [('HP', 'Pavilion'), ('Dell', 'Inspiron'),
                  ('Lenovo', 'IdeaPad'), ('Asus', 'Vivobook')]
        for i in range(800):
            brand, model = brands[i % len(brands)]
            rows.append(fx(
                100 + i,
                f'{brand} {model} {1000 + i} Laptop Intel Core i5 '
                f'16GB RAM 512GB SSD 15.6 inch Windows 11 '
                f'{"Silver" if i % 2 else "Black"}',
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

    def test_derived_pool_exact_semantics(self):
        scopes = [
            {'brand': 'HP'},
            {'brands': ['HP', 'Dell']},
            {'exclude_brands': ['HP']},
            {'exclude_brands': ['HP', 'Dell'], 'max_price': 45000},
            {'min_price': 40000, 'max_price': 40000},
            {'product_type': 'Laptops', 'exclude_brands': ['Dell']},
            {'brand': 'NoSuchBrand'},
        ]
        base = {'category': 'Laptops', 'currency': 'INR'}
        for extra in scopes:
            scope = {**base, **extra}
            master.clear_cache()
            cold = [r['id'] for r in
                    master.light_matches(scope, with_attrs=True)]
            master.clear_cache()
            master.light_matches(base, with_attrs=True)  # warm base
            derived = [r['id'] for r in
                       master.light_matches(scope, with_attrs=True)]
            self.assertEqual(derived, cold, scope)
            # Second call is a derived-cache hit (when cacheable:
            # strictly smaller than the base pool) and identical.
            again = master.light_matches(scope, with_attrs=True)
            self.assertEqual([r['id'] for r in again], cold, scope)
            if 0 < len(cold) < 802:
                stats = master.cache_stats()
                self.assertGreaterEqual(
                    stats['derived_pool_entries'], 1, scope)
                self.assertLessEqual(stats['derived_pool_rows'], 30000)
            # Mutating a returned row cannot pollute the cache.
            if again:
                again[0]['score'] = -999
                fresh = master.light_matches(scope, with_attrs=True)
                self.assertNotEqual(fresh[0].get('score'), -999, scope)
        # NULL-brand row: present unfiltered, dropped by brand filters.
        master.clear_cache()
        master.light_matches(base, with_attrs=True)
        unfiltered = master.light_matches(base, with_attrs=True)
        self.assertTrue(any(r['brand'] is None for r in unfiltered))
        excluded = master.light_matches(
            {**base, 'exclude_brands': ['HP']}, with_attrs=True)
        self.assertFalse(any(r['brand'] is None for r in excluded))

    def test_derived_lru_bounds_and_expiry(self):
        base = {'category': 'Laptops', 'currency': 'INR'}
        with patch.dict(os.environ, {
                'SHOPSMART_DERIVED_POOL_MAX_ENTRIES': '2',
                'SHOPSMART_DERIVED_POOL_MAX_ROWS': '500'}):
            master.light_matches(base, with_attrs=True)
            for brand in ('HP', 'Dell', 'Lenovo'):
                master.light_matches(
                    {**base, 'exclude_brands': [brand]}, with_attrs=True)
                stats = master.cache_stats()
                self.assertLessEqual(stats['derived_pool_entries'], 2)
                self.assertLessEqual(stats['derived_pool_rows'], 500)
        # Expired derived entries are not served.
        master.clear_cache()
        master.light_matches(base, with_attrs=True)
        scope = {**base, 'exclude_brands': ['HP']}
        first = master.light_matches(scope, with_attrs=True)
        self.assertEqual(master.cache_stats()['derived_pool_entries'], 1)
        key = next(iter(master._derived_cache))
        expiry, rows = master._derived_cache[key]
        master._derived_cache[key] = (0.0, rows)  # force expiry
        second = master.light_matches(scope, with_attrs=True)
        self.assertEqual([r['id'] for r in second],
                         [r['id'] for r in first])

    def test_import_invalidates_and_bumps_generation(self):
        base = {'category': 'Laptops', 'currency': 'INR'}
        master.facets(base)
        master.light_matches({**base, 'exclude_brands': ['HP']},
                             with_attrs=True)
        master.catalog_categories()
        before = master.cache_stats()
        self.assertGreater(before['pool_rows'], 0)
        result = master.import_records(
            [{'name': 'ZedBook Ultra 14 Laptop Intel Core i7 32GB RAM '
                      '1TB SSD', 'category': 'Laptops', 'brand': 'Zed',
              'price': 55000, 'currency': 'INR',
              'specs': {'ram_gb': '32'}, 'original_id': 'zed-1'}],
            {'dataset': 'example/fixture', 'license': 'CC0',
             'snapshot': '2025'})
        self.assertEqual(result['imported'], 1)
        after = master.cache_stats()
        self.assertEqual(after['pool_entries'], 0)
        self.assertEqual(after['derived_pool_entries'], 0)
        self.assertEqual(after['facet_entries'], 0)
        self.assertGreater(after['cache_generation'],
                           before['cache_generation'])
        # The imported row is visible immediately (no stale TTL wait).
        rows = master.light_matches({**base, 'brand': 'Zed'},
                                    with_attrs=True)
        self.assertEqual(len(rows), 1)
        self.assertIn('ZedBook', rows[0]['name'])

    def test_catalog_categories_cached_copies(self):
        cats = master.catalog_categories()
        self.assertTrue(any(c['name'] == 'Laptops' for c in cats))
        cats[0]['count'] = -1
        again = master.catalog_categories()
        self.assertNotEqual(again[0]['count'], -1)
        subs = master.subcategories('Laptops')
        self.assertTrue(subs)
        subs[0]['count'] = -1
        self.assertNotEqual(master.subcategories('Laptops')[0]['count'],
                            -1)

    def test_has_product_type(self):
        self.assertTrue(master.has_product_type('Laptops', 'Laptops'))
        self.assertTrue(master.has_product_type('Laptops', 'laptops'))
        self.assertFalse(master.has_product_type('Laptops', 'Shoes'))
        self.assertFalse(master.has_product_type('Laptops', ''))
        self.assertFalse(master.has_product_type('', 'Laptops'))

    def test_chat_hp_then_dell_no_flag_leakage(self):
        d = shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
        names = [p['name'] for p in d['products']]
        self.assertTrue(names, d)
        self.assertFalse(any(n.startswith('HP ') for n in names), names)
        self.assertGreater(d['matching_count'], 0)
        for p in d['products']:
            self.assertNotIn('_identity', p)
            self.assertNotIn('_spec_sig', p)
            self.assertNotIn('_attr_items', p)
        json.dumps(d['products'])  # flags contain frozensets; no leak
        d2 = shopping_chat('Dell nahi chahiye, laptop dikhao under 45000')
        names2 = [p['name'] for p in d2['products']]
        self.assertTrue(names2, d2)
        self.assertFalse(any(n.startswith('Dell ') for n in names2),
                         names2)
        # Derived scopes from both chats are cached and bounded.
        stats = master.cache_stats()
        self.assertLessEqual(stats['derived_pool_entries'], 6)
        self.assertLessEqual(stats['derived_pool_rows'], 30000)
        self.assertLessEqual(stats['pool_rows'], 60000)


if __name__ == '__main__':
    unittest.main()
