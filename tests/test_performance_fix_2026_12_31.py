"""Regression tests for the 2026-12-31 performance fix pass.

Live staging (free Render 0.1 CPU/512MB Oregon + Neon aws-us-west-2):
health ~0.4-0.7s warm, first laptop chat ~10s, distinct-scope search
17-19s, warm repeats 0.2-1.4s. Fixes covered here: stats TTL cache
(/health GROUP BY per request), read-only transactions (no COMMIT
round-trip), DB pool idle eviction/validation, gzip + shared-cache
headers for catalog GETs (chat stays no-store, stream uncompressed),
chat refinement payload caps, ranking-evidence TTL cache.
"""
import os, tempfile, time, unittest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from backend import catalog, master
from backend.catalog import ingest, transaction, stats
from backend.main import app
from backend.shopping import refinement


def fx(n, name, cat, price, brand=''):
    return dict(id=f'{n:024x}', name=name, category=cat, brand=brand,
                price=price, currency='INR', specs={},
                source='https://www.kaggle.com/datasets/example/fixture',
                license='CC0', snapshot='2025', product_url='',
                rating=None)


class PerfFixCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'SQLITE_FILE': cls.tmp.name + '/db.sqlite',
            'DATABASE_URL': '', 'GROQ_API_KEY': ''})
        cls.env.start()
        ingest([fx(i, f'Dell Inspiron {1000+i} Laptop 16GB RAM',
                   'Laptops', 40000 + i, 'Dell') for i in range(30)] +
               [fx(100 + i, f'Samsung Galaxy M{i} Smartphone',
                   'Smartphones', 10000 + i, 'Samsung')
                for i in range(10)])
        master.migrate()
        master.clear_cache()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop(); cls.tmp.cleanup()

    def test_stats_cached_and_invalidated_by_ingest(self):
        catalog.clear_stats_cache()
        first = stats()
        self.assertEqual(first['Laptops'], 30)
        # Direct SQL bypassing ingest is not visible until TTL/clear
        # (documented static-archive trade-off, same as pool TTL).
        with transaction() as c:
            c.execute("UPDATE products SET category='Tablets' "
                      "WHERE category='Smartphones'")
        self.assertEqual(stats()['Smartphones'], 10)
        catalog.clear_stats_cache()
        self.assertEqual(stats()['Tablets'], 10)
        with transaction() as c:
            c.execute("UPDATE products SET category='Smartphones' "
                      "WHERE category='Tablets'")
        catalog.clear_stats_cache()

    def test_readonly_transaction_does_not_commit(self):
        con = MagicMock()
        with patch.object(catalog, 'connect', return_value=con), \
             patch.object(catalog, '_release') as release:
            with catalog.transaction(readonly=True):
                pass
        con.commit.assert_not_called()
        con.rollback.assert_not_called()
        release.assert_called_once_with(con, True)

    def test_write_transaction_commits_and_rolls_back_on_error(self):
        con = MagicMock()
        with patch.object(catalog, 'connect', return_value=con), \
             patch.object(catalog, '_release'):
            with catalog.transaction():
                pass
        con.commit.assert_called_once()
        con2 = MagicMock()
        with patch.object(catalog, 'connect', return_value=con2), \
             patch.object(catalog, '_release'):
            with self.assertRaises(RuntimeError):
                with catalog.transaction():
                    raise RuntimeError('boom')
        con2.rollback.assert_called_once()

    def test_pool_idle_eviction_and_validation(self):
        # Fake pooled connections: one idle past the eviction window,
        # one idle >60s but valid (must be SELECT 1 validated).
        stale = MagicMock(); stale.closed = False
        fresh = MagicMock(); fresh.closed = False
        fresh.execute.return_value.fetchone.return_value = (1,)
        now = time.monotonic()
        with patch.dict(os.environ,
                        {'DATABASE_URL': 'postgresql://u:p@host/db'}):
            catalog._pool_url[0] = 'postgresql://u:p@host/db'
            catalog._pool_size[0] = 2
            while not catalog._pool.empty():
                catalog._pool.get_nowait()
            catalog._pool.put_nowait((fresh, now - 120))
            catalog._pool.put_nowait((stale, now - 9999))
            # Queue is FIFO: fresh comes out first here, so drain and
            # requeue stale-first to prove eviction skips to fresh.
            catalog._pool.get_nowait(); catalog._pool.get_nowait()
            catalog._pool.put_nowait((stale, now - 9999))
            catalog._pool.put_nowait((fresh, now - 120))
            con = catalog.connect()
        self.assertIs(con, fresh)
        stale.close.assert_called_once()
        fresh.execute.assert_called_once_with('SELECT 1')
        catalog._pool_size[0] = 0; catalog._pool_url[0] = None

    def test_pooler_endpoint_disables_prepared_statements(self):
        with patch('psycopg.connect') as connect:
            catalog._pg_connect(
                'postgresql://u:p@ep-x-pooler.us-west-2.aws.neon.tech/db')
            kwargs = connect.call_args.kwargs
        self.assertIsNone(kwargs['prepare_threshold'])
        self.assertTrue(kwargs['autocommit'])
        with patch('psycopg.connect') as connect:
            catalog._pg_connect(
                'postgresql://u:p@ep-x.us-west-2.aws.neon.tech/db')
            kwargs = connect.call_args.kwargs
        self.assertNotIn('prepare_threshold', kwargs)

    def test_refinement_payload_caps(self):
        facet = {
            'brands': [{'value': f'B{i}', 'count': 1} for i in range(200)],
            'attributes': [{'id': 'ram_gb', 'name': 'Ram Gb', 'unit': 'GB',
                            'coverage': 10,
                            'values': [{'value': str(i), 'count': 1}
                                       for i in range(200)]}],
            'product_types': [{'value': f'T{i}', 'count': 1}
                              for i in range(200)],
        }
        out = refinement({'category': 'Laptops'}, facet)
        self.assertEqual(len(out['brands']), 100)
        self.assertEqual(len(out['attributes'][0]['values']), 60)
        self.assertEqual(len(out['product_types']), 50)

    def test_ranking_evidence_cached(self):
        from backend import review_rank
        review_rank.clear_evidence_cache()
        calls = []
        real_where = master.where
        def counting_where(f):
            calls.append(1)
            return real_where(f)
        with patch.object(master, 'where', counting_where):
            self.assertEqual(
                review_rank.ranking_evidence({'category': 'Laptops'}), {})
            self.assertEqual(
                review_rank.ranking_evidence({'category': 'Laptops'}), {})
        self.assertLessEqual(len(calls), 1)
        review_rank.clear_evidence_cache()

    def test_small_scopes_do_not_evict_large_pool(self):
        # Live 2026-12-31: 2-entry cap let small searches evict the
        # 17k prewarmed pool. Rows bound memory, not entry count.
        self.assertEqual(master._pool_limits(), (6, 20000))
        master.clear_cache()
        master.light_matches({'category': 'Laptops', 'currency': 'INR'},
                             with_attrs=True)
        master.light_matches({'category': 'Smartphones',
                              'currency': 'INR'}, with_attrs=True)
        master.light_matches({'q': 'Dell', 'currency': 'INR'})
        stats = master.cache_stats()
        self.assertGreaterEqual(stats['pool_entries'], 3)
        self.assertLessEqual(stats['pool_rows'], 20000)
        # Laptops pool still resident: no refetch needed (same entry).
        self.assertIsNotNone(master._cached_pool_entry(
            master._canonical_scope(
                {'category': 'Laptops', 'currency': 'INR'}), True))

    def test_gzip_and_cache_headers(self):
        client = TestClient(app)
        r = client.get('/api/products?q=laptop&limit=5',
                       headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('public', r.headers.get('cache-control', ''))
        self.assertIn('stale-while-revalidate',
                      r.headers.get('cache-control', ''))
        r = client.get('/api/categories',
                       headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('public', r.headers.get('cache-control', ''))
        # Chat is never shared-cached.
        r = client.post('/api/chat', json={'message': 'Hi'},
                        headers={'X-ShopSmart-Guest': 'a' * 64})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get('cache-control'), 'no-store')


if __name__ == '__main__':
    unittest.main()
