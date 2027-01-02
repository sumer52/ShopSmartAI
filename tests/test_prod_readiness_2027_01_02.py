"""Production-readiness audit 2027-01-02: docs/health exposure, rate limits."""
import os, tempfile, unittest
os.environ.setdefault('SQLITE_FILE', tempfile.mktemp(suffix='.db'))
from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app, guest_limit, EXPENSIVE_GET_PATHS, ASSISTANT_VERSION
from fastapi import HTTPException


class _Req:
    def __init__(self, headers=None):
        self.headers = headers or {}
        self.client = type('C', (), {'host': '127.0.0.1'})()


class ProdReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)

    def test_api_docs_not_public_by_default(self):
        if os.getenv('SHOPSMART_ENABLE_DOCS') == '1':
            self.skipTest('docs explicitly enabled in this environment')
        for path in ('/docs', '/redoc', '/openapi.json'):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertNotIn('documentation', self.client.get('/').json())

    def test_health_is_liveness_only(self):
        with patch('backend.main.stats', return_value={'Laptops': 1}):
            body = self.client.get('/health').json()
        self.assertEqual(body['status'], 'ok')
        self.assertEqual(body['assistant_version'], ASSISTANT_VERSION)
        self.assertIn('catalog_count', body)
        for leaked in ('groq_configured', 'auth_configured',
                       'web_search_configured', 'cache',
                       'master_catalog_ready', 'v3_schema_ready',
                       'retrieval'):
            self.assertNotIn(leaked, body)

    def test_rate_limit_buckets_are_separate_and_bounded(self):
        req = _Req({'x-shopsmart-guest': 'a' * 64})
        for _ in range(3):
            guest_limit(req, limit=3, key='test-bucket-a')
        with self.assertRaises(HTTPException) as ctx:
            guest_limit(req, limit=3, key='test-bucket-a')
        self.assertEqual(ctx.exception.status_code, 429)
        # A different bucket (e.g. search vs chat) is unaffected.
        guest_limit(req, limit=3, key='test-bucket-b')

    def test_expensive_get_paths_cover_search_surfaces(self):
        for path in ('/api/products/search', '/api/products/filters',
                     '/api/products/price-range', '/api/v3/archive-search'):
            self.assertIn(path, EXPENSIVE_GET_PATHS)


if __name__ == '__main__':
    unittest.main()
