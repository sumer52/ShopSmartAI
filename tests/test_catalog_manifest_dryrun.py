"""Dry-run SQL / expected-count tests for catalog_change_manifest.

Synthetic candidates only; no database file is touched (the one
execution test uses an in-memory sqlite DB to prove the generated
UPDATE guards and rollback reversal actually behave as written).
"""
import io
import re
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts.catalog_change_manifest import (
    candidate_deltas, classification_ids, expected_staging_counts,
    ident, main, render_dry_run_sql, render_rollback_sql,
    subcategory_name)


def change(pid, cur_cat, cur_type, cand_cat, cand_type):
    return {'id': pid, 'name': pid, 'current_category': cur_cat,
            'current_type': cur_type, 'candidate_category': cand_cat,
            'candidate_type': cand_type, 'reason': 'synthetic',
            'confidence': 'high', 'uncertain': False, 'change': True,
            'issues': []}


CANDIDATES = [
    change('aaa111', 'Beauty & Personal Care', 'Diapers & Wipes',
           'Baby Care', 'Diapers'),
    change('bbb222', 'Fashion Accessories', 'Other Fashion',
           'Smartwatches', 'Smartwatches'),
    # Same-category type change: moves no category count.
    change('ccc333', 'Furniture', 'Sofas', 'Furniture', 'Lap Desks'),
    {'id': 'ddd444', 'name': 'x', 'current_category': 'Groceries',
     'current_type': 'Rice', 'candidate_category': 'Groceries',
     'candidate_type': 'Rice', 'reason': 'agrees', 'confidence': 'high',
     'uncertain': False, 'change': False, 'issues': []},
]
AGGREGATE = {'Beauty & Personal Care': 1894, 'Baby Care': 2,
             'Fashion Accessories': 3283, 'Smartwatches': 272,
             'Furniture': 6, 'Groceries': 4227}


class SlugIdTests(unittest.TestCase):
    def test_ident_matches_master_slug_rule(self):
        self.assertEqual(ident('Beauty & Personal Care'),
                         'beauty-personal-care')
        self.assertEqual(ident('Books & Stationery'), 'books-stationery')
        self.assertEqual(len(ident('!!!')), 16)  # sha256 fallback

    def test_classification_ids(self):
        ids = classification_ids('Baby Care', 'Diapers')
        self.assertEqual(ids, {'category_id': 'baby-care',
                               'subcategory_id': 'baby-care--diapers',
                               'product_type_key': 'diapers'})
        # type == category uses the classify() display subcategory.
        self.assertEqual(subcategory_name('Smartwatches', 'Smartwatches'),
                         'Wearables')
        self.assertEqual(
            classification_ids('Smartwatches', 'Smartwatches')
            ['subcategory_id'], 'smartwatches--wearables')
        self.assertEqual(
            classification_ids('Laptops', 'Laptops')['subcategory_id'],
            'laptops--portable-computers')


class ExpectedCountsTests(unittest.TestCase):
    def test_deltas_ignore_same_category_and_unchanged(self):
        self.assertEqual(candidate_deltas(CANDIDATES), {
            'Beauty & Personal Care': -1, 'Baby Care': 1,
            'Fashion Accessories': -1, 'Smartwatches': 1})

    def test_expected_staging_counts_math(self):
        expected = expected_staging_counts(AGGREGATE, CANDIDATES)
        self.assertEqual(expected['total_before'], sum(AGGREGATE.values()))
        self.assertEqual(expected['total_after'], expected['total_before'])
        per = expected['per_category']
        self.assertEqual(per['Baby Care'],
                         {'before': 2, 'delta': 1, 'after': 3})
        self.assertEqual(per['Furniture'],
                         {'before': 6, 'delta': 0, 'after': 6})
        self.assertIn('not extrapolated', expected['basis'])

    def test_no_aggregate_no_expected_counts(self):
        self.assertIsNone(expected_staging_counts(None, CANDIDATES))
        self.assertIsNone(expected_staging_counts({}, CANDIDATES))


class DryRunSqlTests(unittest.TestCase):
    def setUp(self):
        self.sql = render_dry_run_sql(CANDIDATES, AGGREGATE)

    def test_guarded_by_default_before_any_write(self):
        guard = self.sql.index("RAISE EXCEPTION 'DRY-RUN ONLY")
        self.assertLess(self.sql.index('BEGIN;'), guard)
        for write in ('CREATE TABLE product_classifications_backup',
                      'INSERT INTO departments',
                      'UPDATE product_classifications SET'):
            self.assertLess(guard, self.sql.index(write), write)
        self.assertIn('\nROLLBACK;', self.sql)
        self.assertNotIn('\nCOMMIT;', self.sql)

    def test_backup_and_assertions_present(self):
        self.assertIn('CREATE TABLE product_classifications_backup_20261230',
                      self.sql)
        self.assertIn('preflight', self.sql)
        self.assertIn('post-check', self.sql)
        # Expected after-count assertion for Baby Care (2 + 1).
        self.assertIn("category Baby Care (baby-care) expected ", self.sql)
        self.assertIn('IF n <> 3 THEN', self.sql)
        self.assertIn('-- Verification (read-only SELECTs', self.sql)

    def test_per_record_updates_guarded_on_current_category(self):
        updates = re.findall(r'^UPDATE product_classifications SET .*$',
                             self.sql, re.M)
        self.assertEqual(len(updates), 3)  # unchanged row excluded
        self.assertIn(
            "category_id = 'baby-care', "
            "subcategory_id = 'baby-care--diapers', "
            "product_type = 'Diapers', product_type_key = 'diapers' "
            "WHERE product_id = 'aaa111' "
            "AND category_id = 'beauty-personal-care';", updates[0])
        self.assertIn("subcategory_id = 'smartwatches--wearables'",
                      updates[1])
        self.assertIn("WHERE product_id = 'ccc333' "
                      "AND category_id = 'furniture';", updates[2])

    def test_rollback_section_commented_in_forward_file(self):
        self.assertIn('-- 6. Rollback (commented out here', self.sql)
        commented = re.findall(r'^-- UPDATE product_classifications',
                               self.sql, re.M)
        self.assertEqual(len(commented), 3)

    def test_owner_approval_removes_guard_and_commits(self):
        sql = render_dry_run_sql(CANDIDATES, AGGREGATE,
                                 owner_approved=True)
        self.assertNotIn('DRY-RUN ONLY: catalog migration requires', sql)
        self.assertIn('OWNER APPROVAL ASSERTED', sql)
        self.assertIn('\nCOMMIT;', sql)
        self.assertNotIn('\nROLLBACK;', sql)


class RollbackSqlTests(unittest.TestCase):
    def test_rollback_reverses_each_record_and_is_guarded(self):
        sql = render_rollback_sql(CANDIDATES, AGGREGATE)
        self.assertIn("RAISE EXCEPTION 'DRY-RUN ONLY", sql)
        updates = re.findall(r'^UPDATE product_classifications SET .*$',
                             sql, re.M)
        self.assertEqual(len(updates), 3)
        self.assertIn(
            "category_id = 'beauty-personal-care', "
            "subcategory_id = 'beauty-personal-care--diapers-wipes', "
            "product_type = 'Diapers & Wipes', "
            "product_type_key = 'diapers & wipes' "
            "WHERE product_id = 'aaa111' AND category_id = 'baby-care';",
            updates[0])
        approved = render_rollback_sql(CANDIDATES, AGGREGATE,
                                       owner_approved=True)
        self.assertNotIn('DRY-RUN ONLY: catalog rollback requires',
                         approved)
        self.assertIn('\nCOMMIT;', approved)


class GeneratedSqlExecutionTests(unittest.TestCase):
    """Run the extracted INSERT/UPDATE statements (sqlite-compatible
    subset) against an in-memory DB: forward moves rows only when the
    current-category guard matches; rollback restores them."""

    def _statements(self, sql, prefixes):
        return [line for line in sql.splitlines()
                if line.startswith(prefixes)]

    def test_forward_then_rollback_round_trip(self):
        con = sqlite3.connect(':memory:')
        con.executescript(
            'CREATE TABLE departments (id TEXT PRIMARY KEY, name TEXT);'
            'CREATE TABLE categories (id TEXT PRIMARY KEY,'
            ' department_id TEXT, name TEXT);'
            'CREATE TABLE subcategories (id TEXT PRIMARY KEY,'
            ' category_id TEXT, name TEXT);'
            'CREATE TABLE product_classifications (product_id TEXT'
            ' PRIMARY KEY, category_id TEXT, subcategory_id TEXT,'
            ' product_type TEXT, product_type_key TEXT);')
        for c in CANDIDATES[:3]:
            ids = classification_ids(c['current_category'],
                                     c['current_type'])
            con.execute(
                'INSERT INTO product_classifications VALUES (?,?,?,?,?)',
                (c['id'], ids['category_id'], ids['subcategory_id'],
                 c['current_type'], ids['product_type_key']))
        # A stale row: already moved elsewhere; its guard must not fire.
        con.execute("UPDATE product_classifications SET "
                    "category_id='groceries' WHERE product_id='bbb222'")

        forward = render_dry_run_sql(CANDIDATES, AGGREGATE,
                                     owner_approved=True)
        for stmt in self._statements(
                forward, ('INSERT INTO departments',
                          'INSERT INTO categories',
                          'INSERT INTO subcategories',
                          'UPDATE product_classifications')):
            con.execute(stmt)
        rows = dict(con.execute(
            'SELECT product_id, category_id FROM '
            'product_classifications'))
        self.assertEqual(rows, {'aaa111': 'baby-care',
                                'bbb222': 'groceries',  # guard held
                                'ccc333': 'furniture'})
        self.assertEqual(con.execute(
            "SELECT subcategory_id FROM product_classifications "
            "WHERE product_id='ccc333'").fetchone()[0],
            'furniture--lap-desks')

        rollback = render_rollback_sql(CANDIDATES, AGGREGATE,
                                       owner_approved=True)
        for stmt in self._statements(
                rollback, ('INSERT INTO departments',
                           'INSERT INTO categories',
                           'INSERT INTO subcategories',
                           'UPDATE product_classifications')):
            con.execute(stmt)
        rows = {pid: (cat, typ) for pid, cat, typ in con.execute(
            'SELECT product_id, category_id, product_type FROM '
            'product_classifications')}
        self.assertEqual(rows['aaa111'],
                         ('beauty-personal-care', 'Diapers & Wipes'))
        self.assertEqual(rows['ccc333'], ('furniture', 'Sofas'))
        con.close()


class NoDbWriteTests(unittest.TestCase):
    def test_script_source_has_no_db_write_path(self):
        source = Path(__file__).resolve().parents[1].joinpath(
            'scripts', 'catalog_change_manifest.py').read_text()
        # sqlite is opened read-only only; no other DB client imported.
        self.assertIn('mode=ro', source)
        self.assertEqual(source.count('sqlite3.connect'), 1)
        for forbidden in ('psycopg', 'DATABASE_URL', 'sqlalchemy'):
            self.assertNotIn(forbidden, source)

    def test_main_writes_sql_files_but_never_creates_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'missing.sqlite'
            dry = Path(tmp) / 'dry.sql'
            rb = Path(tmp) / 'rollback.sql'
            with redirect_stdout(io.StringIO()):
                rc = main(['--db', str(db),
                           '--dry-run-sql-out', str(dry),
                           '--rollback-sql-out', str(rb)])
            self.assertEqual(rc, 0)
            self.assertFalse(db.exists())  # no DB created/written
            self.assertIn('DRY-RUN ONLY', dry.read_text())
            self.assertIn('DRY-RUN ONLY', rb.read_text())
            # Approval flag flips the guard, still no DB file.
            with redirect_stdout(io.StringIO()):
                main(['--db', str(db), '--dry-run-sql-out', str(dry),
                      '--i-have-owner-approval'])
            self.assertNotIn('DRY-RUN ONLY: catalog migration requires',
                             dry.read_text())
            self.assertFalse(db.exists())


if __name__ == '__main__':
    unittest.main()
