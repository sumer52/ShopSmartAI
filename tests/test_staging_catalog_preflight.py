import json
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from scripts.staging_catalog_preflight import local_fingerprints, pg_json, validated_url


class StagingCatalogPreflightTests(unittest.TestCase):
    def test_numeric_and_object_order(self):
        self.assertEqual(pg_json({"price": Decimal("12.00"), "id": "a", "rating": None}),
                         '{"id": "a", "price": 12, "rating": null}')

    def test_semantically_equivalent_raw_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("a.sqlite", "b.sqlite")]
            for path, payload in zip(paths, ['{"id":"a","price":12.00,"rating":null}', '{"rating": null, "price": 12, "id": "a"}']):
                with sqlite3.connect(path) as conn:
                    conn.execute("CREATE TABLE products(id TEXT PRIMARY KEY,payload TEXT)")
                    conn.execute("INSERT INTO products VALUES (?,?)", ("a", payload))
            self.assertEqual(local_fingerprints(paths[0]), local_fingerprints(paths[1]))
            with sqlite3.connect(paths[1]) as conn:
                conn.execute("UPDATE products SET payload=?", (json.dumps({"id": "a", "price": 13, "rating": None}),))
            self.assertNotEqual(local_fingerprints(paths[0]), local_fingerprints(paths[1]))

    def test_target_guard(self):
        url = "postgresql://role:example@staging.invalid/shopsmart"
        self.assertEqual(validated_url(url, "staging.invalid", "shopsmart"), url)
        with self.assertRaises(ValueError):
            validated_url(url, "production.invalid", "shopsmart")
        with self.assertRaises(ValueError):
            validated_url(url, "staging.invalid", "wrong")
        with self.assertRaises(ValueError):
            validated_url("sqlite:///tmp/data", "staging.invalid", "shopsmart")
