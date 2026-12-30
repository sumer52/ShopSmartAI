"""Regression for a real catalog watch-band listing incorrectly exposed as a phone."""
import sqlite3
import unittest
from backend.master import where
from backend.taxonomy import classify

STRAP = "EDNITA Redmi Watch 2 Lite & Redmi GPS Smart Watch Band Strap with Soft Silicone Classic Strap & Secure Buckle - Black - Pack of 1"
PHONE = "Redmi Note 12 5G 6 GB RAM"
SOURCE = "https://www.kaggle.com/datasets/vendor/mixed-catalog"


class CatalogIdentityRegression(unittest.TestCase):
    def test_phone_model_regex_does_not_override_watch_strap_identity(self):
        strap = {"name": STRAP, "category": "Smartwatches", "source": SOURCE, "specs": {}}
        phone = {"name": PHONE, "category": "Smartphones", "source": SOURCE, "specs": {}}
        self.assertEqual(classify(strap)[1:], ("Computer Accessories", "Watch Accessories", "Watch Accessories"))
        self.assertEqual(classify(phone)[1], "Smartphones")

    def test_phone_budget_search_excludes_existing_bad_classification(self):
        # Simulate a catalog that has not yet reclassified historical rows.
        with sqlite3.connect(":memory:") as db:
            db.executescript("""
                CREATE TABLE products (id TEXT, name TEXT, category TEXT, currency TEXT, price REAL);
                CREATE TABLE classifications (product_id TEXT, category_id TEXT);
                CREATE TABLE categories (id TEXT, name TEXT);
            """)
            db.execute("INSERT INTO categories VALUES (?,?)", ("smartphones", "Smartphones"))
            db.executemany("INSERT INTO products VALUES (?,?,?,?,?)", [
                ("strap", STRAP, "Smartwatches", "INR", 158),
                ("phone", PHONE, "Smartphones", "INR", 9000),
                ("over_budget", "Redmi Note 11", "Smartphones", "INR", 11000),
                ("bundle", "Smartphone and watch band strap bundle", "Smartphones", "INR", 9500),
            ])
            db.executemany("INSERT INTO classifications VALUES (?,?)", [
                (record_id, "smartphones") for record_id in ("strap", "phone", "over_budget", "bundle")
            ])
            condition, args = where({"category": "Smartphones", "currency": "INR", "max_price": 10000})
            matches = db.execute(
                "SELECT p.id FROM products p JOIN classifications pc ON pc.product_id=p.id "
                "JOIN categories c ON c.id=pc.category_id" + condition + " ORDER BY p.price", args
            ).fetchall()
            self.assertEqual(matches, [("phone",), ("bundle",)])


if __name__ == "__main__":
    unittest.main()
