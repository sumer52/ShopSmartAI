#!/usr/bin/env python3
"""Read-only catalog change manifest for ShopSmart AI (2026-12-30 audit).

Machine-validates every record it is given and emits, per record, a
candidate change {id, current_category, candidate_category,
candidate_type, reason, confidence, uncertain} plus exact count summaries.
It NEVER writes to any database: sqlite is opened mode=ro, and the only
file writes are the explicit --json-out / --md-out paths.

Inputs (any combination; records are pooled with their source labelled):
  --db PATH        sqlite catalog (default catalog/local.sqlite).
                   Handles missing/empty (0-byte) DBs and DBs without a
                   products table gracefully: 0 local records, stated
                   honestly. Payload JSON column or flat columns both work;
                   a product_classifications join is used when present.
  --csv PATH       record CSV (id,name/title,category,price,...) OR the
                   27-category inventory evidence CSV (aggregate counts;
                   no per-record candidates can be derived from aggregates,
                   and none are invented).
  --audit-md PATH  audit markdown with a title-evidence sample
                   ("### Category (n/total)" + "- #k Title — ₹price; ...
                   inferred type: X; record ID: ..."). Candidates are
                   computed for that SAMPLE only and labelled as such.

The staging catalog holds 45,650 records; an all-record manifest requires
a read-only staging DB export approved by the owner. Until then this
script reports exactly what it was given -- never extrapolated counts as
if they were all-record counts, and never a claim that all records were
manually verified.

Migration prep (still no DB write, ever):
  --dry-run-sql-out PATH   PostgreSQL migration script for the candidate
                           rows: backup snapshot, taxonomy upserts,
                           per-record UPDATEs guarded on the expected
                           current category_id, before/after count
                           assertions, verification SELECTs, and the
                           rollback section (commented out).
  --rollback-sql-out PATH  Standalone per-record rollback script
                           (candidate -> current).
  Both SQL files are approval-gated: without --i-have-owner-approval
  they start a transaction and immediately RAISE, so running one
  changes nothing. With the flag the guard is omitted (executable
  SQL), but this script still never connects to or writes any DB --
  a human runs the file, after approval, or nobody does.

Usage:
  python3 scripts/catalog_change_manifest.py [--db PATH] [--csv PATH]
      [--audit-md PATH] [--json-out PATH] [--md-out PATH]
      [--dry-run-sql-out PATH] [--rollback-sql-out PATH]
      [--i-have-owner-approval]
Default output: JSON summary + per-record candidates on stdout.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.category_schemas import CATEGORY_SCHEMAS, validate_product  # noqa: E402
from backend.identity import identity_mismatch, primary_identity  # noqa: E402
from backend.taxonomy import DEPARTMENTS, norm, slug  # noqa: E402

STAGING_TOTAL = 45650


def candidate_for(record):
    """Per-record candidate change. Candidate category/type come from the
    primary-item identity validator; price/spec flags come from
    validate_product. Uncertain records keep their current category and
    go to the review queue -- IDs and raw values are preserved."""
    name = record.get('name') or ''
    current = record.get('category') or 'Other'
    product_type = record.get('product_type')
    mismatch = identity_mismatch(name, current, product_type)
    ident = primary_identity(name, current, product_type)
    validation = validate_product(current, record)
    hard_issues = [i for i in validation['issues']
                   if not i.startswith('unknown:')]
    if mismatch:
        return {'id': record.get('id'), 'name': name,
                'current_category': current,
                'current_type': product_type,
                'candidate_category': mismatch['candidate_category'],
                'candidate_type': mismatch['candidate_type'],
                'reason': mismatch['reason'],
                'confidence': mismatch['confidence'],
                'uncertain': False, 'change': True,
                'issues': hard_issues}
    uncertain = bool(validation['uncertain'])
    return {'id': record.get('id'), 'name': name,
            'current_category': current,
            'current_type': product_type,
            'candidate_category': current,
            'candidate_type': (ident['candidate_type'] if ident
                               else product_type),
            'reason': ('uncertain identity/price/spec: review queue'
                       if uncertain else 'identity agrees with category'),
            'confidence': ident['confidence'] if ident else None,
            'uncertain': uncertain, 'change': False,
            'issues': hard_issues}


def candidate_deltas(candidates):
    """Net per-category movement from candidate changes only. A
    same-category type change (e.g. Furniture/Sofas -> Furniture/Lap
    Desks) moves no category count."""
    deltas = Counter()
    for c in candidates:
        if c['change'] and c['current_category'] != c['candidate_category']:
            deltas[c['current_category']] -= 1
            deltas[c['candidate_category']] += 1
    return {cat: d for cat, d in deltas.items() if d}


def expected_staging_counts(aggregate, candidates):
    """Expected staging counts IF ONLY the validated candidates were
    applied to the inventory aggregate: aggregate +/- candidate deltas.
    Explicitly NOT an extrapolation of the sample to all records --
    unvalidated records are assumed unchanged, which is exactly the
    assumption a sample-only migration would make. Returns None when
    no aggregate evidence was supplied."""
    if not aggregate:
        return None
    deltas = candidate_deltas(candidates)
    counts = {}
    for cat in sorted(set(aggregate) | set(deltas)):
        before = aggregate.get(cat, 0)
        delta = deltas.get(cat, 0)
        counts[cat] = {'before': before, 'delta': delta,
                       'after': before + delta}
    return {
        'basis': ('inventory aggregate +/- validated candidate deltas '
                  'only; not extrapolated, unvalidated records assumed '
                  'unchanged'),
        'total_before': sum(aggregate.values()),
        'total_after': sum(v['after'] for v in counts.values()),
        'per_category': counts,
    }


def summarize(records, candidates, aggregate=None):
    before = Counter(c['current_category'] for c in candidates)
    after = Counter(c['candidate_category'] for c in candidates)
    categories = sorted(set(CATEGORY_SCHEMAS) | set(before) | set(after))
    return {
        'total_records': len(records),
        'candidate_changes': sum(1 for c in candidates if c['change']),
        'uncertain_review_queue': sum(1 for c in candidates
                                      if c['uncertain']),
        'unchanged': sum(1 for c in candidates
                         if not c['change'] and not c['uncertain']),
        'price_or_spec_flagged': sum(
            1 for c in candidates
            if any(i.startswith(('implausible_price', 'spec_anomaly'))
                   for i in c['issues'])),
        'per_category_before_after': {
            cat: {'before': before.get(cat, 0), 'after': after.get(cat, 0)}
            for cat in categories},
        'candidate_category_deltas': candidate_deltas(candidates),
        'expected_staging_counts_if_only_validated_candidates_applied':
            expected_staging_counts(aggregate, candidates),
    }


# --- Dry-run / rollback SQL generation (text only; never executed) ----
# ID formation mirrors backend/master.py `_upsert` + backend/taxonomy.py
# `classify`: category_id = ident(cat), subcategory_id =
# category_id + '--' + ident(sub), product_type_key = norm(type), where
# ident(s) = slug(s) or sha256(s)[:16], and sub = type unless type ==
# category, in which case a fixed display subcategory is used.
# backend.master is deliberately not imported (heavy, import-time
# effects); slug/norm/DEPARTMENTS come from backend.taxonomy directly.
_SUBCATEGORY_WHEN_TYPE_IS_CATEGORY = {
    'Laptops': 'Portable Computers', 'Smartphones': 'Mobile Phones',
    'Televisions': 'TV & Display', 'Smartwatches': 'Wearables',
    'Watches': 'Wristwatches', 'Headphones': 'Personal Audio'}


def ident(s):
    return slug(s) or hashlib.sha256(str(s).encode()).hexdigest()[:16]


def subcategory_name(category, product_type):
    if product_type and product_type != category:
        return product_type
    return _SUBCATEGORY_WHEN_TYPE_IS_CATEGORY.get(category, category)


def classification_ids(category, product_type):
    """The (category_id, subcategory_id, product_type_key) a row for
    category/product_type carries in product_classifications."""
    cid = ident(category)
    return {'category_id': cid,
            'subcategory_id': cid + '--' + ident(
                subcategory_name(category, product_type)),
            'product_type_key': norm(product_type or category)}


def _sql_str(value):
    return "'" + str(value).replace("'", "''") + "'"


def _sql_comment(text):
    return '-- ' + str(text).replace('\n', ' ')[:200]


def _changes(candidates):
    return [c for c in candidates if c['change'] and c.get('id')]


def _taxonomy_inserts(changes, side):
    """INSERT ... ON CONFLICT DO NOTHING for the department/category/
    subcategory rows the target side needs (FK targets for the
    UPDATEs). Existing rows are never modified."""
    departments, categories, subcategories = {}, {}, {}
    for c in changes:
        cat = c[f'{side}_category']
        typ = c[f'{side}_type'] or cat
        dept = DEPARTMENTS.get(cat, 'Other')
        cid = ident(cat)
        sid = classification_ids(cat, typ)['subcategory_id']
        departments[ident(dept)] = dept
        categories[cid] = (ident(dept), cat)
        subcategories[sid] = (cid, subcategory_name(cat, typ))
    lines = []
    for did, name in sorted(departments.items()):
        lines.append(
            'INSERT INTO departments (id, name) VALUES '
            f'({_sql_str(did)}, {_sql_str(name)}) ON CONFLICT (id) DO NOTHING;')
    for cid, (did, name) in sorted(categories.items()):
        lines.append(
            'INSERT INTO categories (id, department_id, name) VALUES '
            f'({_sql_str(cid)}, {_sql_str(did)}, {_sql_str(name)}) '
            'ON CONFLICT (id) DO NOTHING;')
    for sid, (cid, name) in sorted(subcategories.items()):
        lines.append(
            'INSERT INTO subcategories (id, category_id, name) VALUES '
            f'({_sql_str(sid)}, {_sql_str(cid)}, {_sql_str(name)}) '
            'ON CONFLICT (id) DO NOTHING;')
    return lines


def _update_statement(change, from_side, to_side):
    """One guarded UPDATE: only fires if the row is still in the
    expected from-side category, so a stale manifest cannot silently
    reclassify a row that has already moved."""
    target_cat = change[f'{to_side}_category']
    target_type = change[f'{to_side}_type'] or target_cat
    ids = classification_ids(target_cat, target_type)
    from_cid = ident(change[f'{from_side}_category'])
    return (
        'UPDATE product_classifications SET '
        f"category_id = {_sql_str(ids['category_id'])}, "
        f"subcategory_id = {_sql_str(ids['subcategory_id'])}, "
        f'product_type = {_sql_str(target_type)}, '
        f"product_type_key = {_sql_str(ids['product_type_key'])} "
        f"WHERE product_id = {_sql_str(change['id'])} "
        f'AND category_id = {_sql_str(from_cid)};')


def _count_assertions(expected, label):
    """DO blocks raising unless per-category classification counts
    equal `expected` {category_name: count}. Only categories passed
    in are asserted."""
    lines = []
    for cat in sorted(expected):
        cid = ident(cat)
        lines += [
            'DO $$ DECLARE n bigint; BEGIN',
            '  SELECT count(*) INTO n FROM product_classifications '
            f'WHERE category_id = {_sql_str(cid)};',
            f'  IF n <> {expected[cat]} THEN RAISE EXCEPTION '
            f"{_sql_str(f'{label}: category {cat} ({cid}) expected ')}"
            f" || {expected[cat]} || ' rows, found ' || n; END IF;",
            'END $$;']
    return lines


def _matched_assertion(changes, side, label):
    """DO block raising unless every candidate row currently sits in
    its expected `side` category (catches stale manifests and rows
    whose UPDATE guard would not fire)."""
    if not changes:
        return [_sql_comment(f'{label}: no candidate rows')]
    values = ',\n    '.join(
        f"({_sql_str(c['id'])}, {_sql_str(ident(c[f'{side}_category']))})"
        for c in changes)
    return [
        'DO $$ DECLARE n bigint; BEGIN',
        '  SELECT count(*) INTO n FROM product_classifications pc',
        f'  JOIN (VALUES\n    {values}\n  ) AS expected(product_id, category_id)',
        '    ON expected.product_id = pc.product_id',
        '   AND expected.category_id = pc.category_id;',
        f'  IF n <> {len(changes)} THEN RAISE EXCEPTION '
        f"{_sql_str(label + ': expected ')} || {len(changes)} || "
        "' candidate rows in expected category, found ' || n; END IF;",
        'END $$;']


def _sql_header(kind, changes, owner_approved):
    lines = [
        f'-- ShopSmart AI catalog {kind} -- generated 2026-12-30 by',
        '-- scripts/catalog_change_manifest.py from audit evidence.',
        f'-- Candidate rows: {len(changes)} (validated sample only; NOT',
        '-- an all-record migration and NOT extrapolated).',
        '-- Dialect: PostgreSQL (staging). The generator never connects',
        '-- to or writes any database; a human runs this file or nobody',
        '-- does. fingerprint is a name/currency hash (backend/master.py)',
        '-- so it is unaffected; attributes_json is left untouched and',
        '-- may need a category-attribute review after reclassification.',
    ]
    if owner_approved:
        lines += [
            '-- OWNER APPROVAL ASSERTED via --i-have-owner-approval at',
            '-- generation time: the dry-run guard is omitted and this',
            '-- file COMMITS. Re-confirm approval, target database and',
            '-- backup before running.']
    else:
        lines += [
            '-- DRY-RUN ONLY: no owner approval was asserted. The guard',
            '-- below aborts the transaction immediately, so running',
            '-- this file changes nothing. Regenerate with',
            '-- --i-have-owner-approval only after explicit owner',
            '-- approval of the manifest, metrics and rollback plan.']
    return lines


def _guard(owner_approved, kind):
    if owner_approved:
        return ['BEGIN;']
    return [
        'BEGIN;',
        "DO $$ BEGIN RAISE EXCEPTION 'DRY-RUN ONLY: catalog "
        f"{kind} requires explicit owner approval; regenerate with "
        "--i-have-owner-approval after approval. Nothing was changed.'; "
        'END $$;',
        '-- Everything below is unreachable in dry-run mode: the RAISE',
        '-- aborts this transaction, and later statements error until',
        '-- the ROLLBACK at the end of the transaction block.']


def render_dry_run_sql(candidates, aggregate=None, owner_approved=False):
    """Forward migration script (text). Guarded dry-run unless
    owner_approved; never executed by this script either way."""
    changes = _changes(candidates)
    expected = expected_staging_counts(aggregate, candidates)
    lines = _sql_header('migration (dry-run)', changes, owner_approved)
    lines += ['', *_guard(owner_approved, 'migration'), '']
    lines += [
        '-- 1. Backup snapshot (fails if the snapshot already exists, so',
        '--    a previous backup is never overwritten). Record row',
        '--    counts + a DB-level snapshot/export alongside this.',
        'CREATE TABLE product_classifications_backup_20261230 AS',
        '  SELECT * FROM product_classifications;',
        'CREATE TABLE categories_backup_20261230 AS SELECT * FROM categories;',
        'CREATE TABLE subcategories_backup_20261230 AS',
        '  SELECT * FROM subcategories;',
        'CREATE TABLE departments_backup_20261230 AS SELECT * FROM departments;',
        '',
        '-- 2. Preflight: every candidate row is still in its expected',
        '--    current category, and (when inventory evidence was',
        '--    supplied) staging counts still match the aggregate.',
        *_matched_assertion(changes, 'current', 'preflight'),
    ]
    if expected:
        lines += _count_assertions(
            {cat: v['before'] for cat, v in expected['per_category'].items()
             if v['delta']}, 'preflight count')
    lines += [
        '',
        '-- 3. Taxonomy rows the candidate side needs (FK targets).',
        *_taxonomy_inserts(changes, 'candidate'),
        '',
        '-- 4. Per-record reclassification, each guarded on the expected',
        '--    current category_id.',
    ]
    for c in changes:
        lines.append(_sql_comment(
            f"{c['id']}: {c['current_category']}/{c['current_type']} -> "
            f"{c['candidate_category']}/{c['candidate_type']} "
            f"({c['reason']}; confidence {c['confidence']})"))
        lines.append(_update_statement(c, 'current', 'candidate'))
    lines += [
        '',
        '-- 5. Post-checks: all candidate rows landed, and per-category',
        '--    counts equal aggregate +/- candidate deltas (sample',
        '--    candidates only; not extrapolated).',
        *_matched_assertion(changes, 'candidate', 'post-check'),
    ]
    if expected:
        lines += _count_assertions(
            {cat: v['after'] for cat, v in expected['per_category'].items()
             if v['delta']}, 'post-check count')
        lines += [
            'DO $$ DECLARE n bigint; BEGIN',
            '  SELECT count(*) INTO n FROM product_classifications;',
            f"  IF n <> {expected['total_after']} THEN RAISE EXCEPTION "
            f"'post-check total: expected {expected['total_after']} "
            "classification rows, found ' || n; END IF;",
            'END $$;']
    lines += ['', 'COMMIT;' if owner_approved else 'ROLLBACK;', '']
    lines += _verification_block(changes, expected)
    lines += ['', '-- 6. Rollback (commented out here; the standalone',
              '--    rollback file is the same statements, guarded the',
              '--    same way). Exact alternative: restore',
              '--    product_classifications from',
              '--    product_classifications_backup_20261230.']
    for line in _rollback_body(changes):
        lines.append('-- ' + line if line else '--')
    lines.append('')
    return '\n'.join(lines)


def _rollback_body(changes):
    lines = ['-- Taxonomy rows the current side needs (FK targets).',
             *_taxonomy_inserts(changes, 'current'),
             '-- Per-record reversal, each guarded on the candidate',
             '-- category_id. NOTE: the restored subcategory_id is',
             '-- derived with the classify() rule; if a row originally',
             '-- carried a different subcategory, restore that row from',
             '-- product_classifications_backup_20261230 instead.']
    for c in changes:
        lines.append(_sql_comment(
            f"{c['id']}: {c['candidate_category']}/{c['candidate_type']}"
            f" -> {c['current_category']}/{c['current_type']}"))
        lines.append(_update_statement(c, 'candidate', 'current'))
    lines += ['-- Post-check: all rows back in their current category.',
              *_matched_assertion(changes, 'current', 'rollback post-check')]
    return lines


def render_rollback_sql(candidates, aggregate=None, owner_approved=False):
    """Standalone rollback script (text), guarded like the forward
    script. `aggregate` is accepted for symmetry/future count checks."""
    changes = _changes(candidates)
    expected = expected_staging_counts(aggregate, candidates)
    lines = _sql_header('rollback', changes, owner_approved)
    lines += ['', *_guard(owner_approved, 'rollback'), '']
    lines += [
        '-- Preflight: every candidate row is in its candidate category',
        '-- (i.e. the forward migration actually ran).',
        *_matched_assertion(changes, 'candidate', 'rollback preflight'),
        '',
        *_rollback_body(changes),
    ]
    if expected:
        lines += ['', '-- Counts must be back to the pre-migration '
                      'aggregate.',
                  *_count_assertions(
                      {cat: v['before']
                       for cat, v in expected['per_category'].items()
                       if v['delta']}, 'rollback count')]
    lines += ['', 'COMMIT;' if owner_approved else 'ROLLBACK;', '']
    lines += _verification_block(changes, expected, rolled_back=True)
    lines.append('')
    return '\n'.join(lines)


def _verification_block(changes, expected, rolled_back=False):
    lines = [
        '-- Verification (read-only SELECTs; safe to run on their own).',
        '-- Candidate rows in their '
        + ('original' if rolled_back else 'candidate') + ' category:',
        'SELECT pc.product_id, pc.category_id, pc.subcategory_id,',
        '       pc.product_type, pc.product_type_key',
        'FROM product_classifications pc',
        'WHERE pc.product_id IN ('
        + (', '.join(_sql_str(c['id']) for c in changes) or 'NULL') + ')',
        'ORDER BY pc.product_id;',
        '-- Per-category counts vs expected '
        + ('pre-migration' if rolled_back else 'post-migration')
        + ' (aggregate +/- sample candidate deltas only):',
        'SELECT c.name AS category, count(pc.product_id) AS rows',
        'FROM categories c',
        'LEFT JOIN product_classifications pc ON pc.category_id = c.id',
        'GROUP BY c.name ORDER BY c.name;',
    ]
    if expected:
        key = 'before' if rolled_back else 'after'
        for cat in sorted(expected['per_category']):
            v = expected['per_category'][cat]
            if v['delta']:
                lines.append(_sql_comment(
                    f"expected {cat}: {v[key]} "
                    f"(before {v['before']}, delta {v['delta']:+d}, "
                    f"after {v['after']})"))
        lines.append(_sql_comment(
            f"expected total classification rows: "
            f"{expected['total_before']} (unchanged by reclassification)"))
    return lines


def load_db(path):
    """Read-only sqlite load. Returns (records, note). Never creates or
    modifies the file."""
    p = Path(path)
    if not p.exists():
        return [], f'database {path} does not exist; 0 local records'
    if p.stat().st_size == 0:
        return [], f'database {path} is empty (0 bytes); 0 local records'
    try:
        con = sqlite3.connect(f'file:{p}?mode=ro', uri=True)
    except sqlite3.Error as e:
        return [], f'database {path} unreadable read-only ({e}); 0 local records'
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if 'products' not in tables:
            return [], (f'database {path} has no products table '
                        f'(tables: {sorted(tables) or "none"}); 0 local records')
        cols = [r[1] for r in con.execute('PRAGMA table_info(products)')]
        records = []
        if 'payload' in cols:
            # Prefer the classified category when classifications exist.
            if {'product_classifications', 'categories'} <= tables:
                rows = con.execute(
                    'SELECT p.payload, c.name, pc.product_type FROM products p '
                    'LEFT JOIN product_classifications pc ON pc.product_id=p.id '
                    'LEFT JOIN categories c ON c.id=pc.category_id').fetchall()
                for payload, cat, ptype in rows:
                    rec = json.loads(payload)
                    if cat:
                        rec['source_category'] = rec.get('category')
                        rec['category'] = cat
                    if ptype:
                        rec['product_type'] = ptype
                    records.append(rec)
            else:
                for (payload,) in con.execute('SELECT payload FROM products'):
                    records.append(json.loads(payload))
        else:
            cur = con.execute('SELECT * FROM products')
            names = [d[0] for d in cur.description]
            for row in cur.fetchall():
                rec = dict(zip(names, row))
                rec.setdefault('name', rec.get('title'))
                rec.setdefault('specs', {})
                records.append(rec)
        return records, f'{len(records)} records read read-only from {path}'
    except sqlite3.Error as e:
        return [], f'database {path} read failed ({e}); 0 local records'
    finally:
        con.close()


def load_csv(path):
    """Record CSV -> records; inventory aggregate CSV -> (records=[],
    aggregate counts). Aggregates never become invented per-record rows."""
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return [], None, f'csv {path} has no rows'
    fields = set(rows[0])
    if 'records' in fields and not ({'name', 'title'} & fields):
        aggregate = {r['category']: int(r['records']) for r in rows
                     if r.get('category') and str(r.get('records', '')).isdigit()}
        return [], aggregate, (f'csv {path} is the category-inventory '
                               f'aggregate ({sum(aggregate.values())} staging '
                               'records across '
                               f'{len(aggregate)} categories); per-record '
                               'candidates cannot be derived from aggregates')
    records = []
    for r in rows:
        rec = {'id': r.get('id') or r.get('record_id'),
               'name': r.get('name') or r.get('title') or '',
               'category': r.get('category') or 'Other',
               'product_type': r.get('product_type') or r.get('inferred_type'),
               'brand': r.get('brand') or '',
               'price': _price(r.get('price')),
               'currency': r.get('currency') or 'INR',
               'specs': {}}
        records.append(rec)
    return records, None, f'{len(records)} records read from csv {path}'


def _price(v):
    try:
        return float(str(v).replace(',', '').replace('₹', '')) if v else None
    except ValueError:
        return None


_AUDIT_HEAD = re.compile(r'^###\s+(.+?)\s+\((\d+)/(\d+)\)\s*$')
_AUDIT_LINE = re.compile(
    r'^- #\d+\s+(.+?)\s+—\s+₹([\d,.]+);.*?inferred type:\s*([^;]+);'
    r'\s*record ID:\s*([0-9a-f]+)', re.I)


def load_audit_md(path):
    """Parse the audit title-evidence SAMPLE. The heading category is the
    stored category; inferred type is kept as current_type."""
    records, current_cat = [], None
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        head = _AUDIT_HEAD.match(line.strip())
        if head:
            current_cat = head.group(1).strip()
            continue
        m = _AUDIT_LINE.match(line.strip())
        if m and current_cat:
            records.append({'id': m.group(4), 'name': m.group(1).strip(),
                            'category': current_cat,
                            'product_type': m.group(3).strip(),
                            'price': _price(m.group(2)),
                            'currency': 'INR', 'brand': '', 'specs': {}})
    return records, (f'{len(records)} title-evidence SAMPLE records parsed '
                     f'from {path} (stratified sample, not all records)')


def render_markdown(result):
    s = result['summary']
    lines = [
        '# Catalog change manifest — 2026-12-30',
        '',
        'Read-only machine validation. **No database was written, no '
        'production data was changed, and no reclassification has been '
        'applied.** Any migration requires separate explicit owner '
        'approval (see gate below).',
        '',
        '## Inputs and honest scope',
        '',
    ]
    for note in result['input_notes']:
        lines.append(f'- {note}')
    lines += [
        f'- Staging catalog total (audit evidence): {STAGING_TOTAL:,} records.',
        f"- Records machine-validated in this run: {s['total_records']:,}.",
    ]
    if s['total_records'] < STAGING_TOTAL:
        lines.append(
            '- **This is not an all-record manifest.** The local catalog is '
            'empty and no staging export was available to this run. An '
            'all-record manifest requires a read-only staging DB export '
            '(owner-approved), then: `python3 '
            'scripts/catalog_change_manifest.py --db <export.sqlite> '
            '--json-out manifest.json --md-out '
            'docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`. Counts below '
            'describe only the records actually validated; they are not '
            'extrapolated to 45,650 and not a claim that every product '
            'was manually verified.')
    if result.get('inventory_aggregate'):
        agg = result['inventory_aggregate']
        lines += ['', '### Staging inventory (aggregate evidence CSV)', '',
                  '| Category | Staging records |', '|---|---:|']
        for cat in sorted(agg):
            lines.append(f'| {cat} | {agg[cat]:,} |')
        lines.append(f'| **Total** | **{sum(agg.values()):,}** |')
    lines += [
        '',
        '## Candidate-change summary (validated records only)',
        '',
        f"- Total validated: {s['total_records']:,}",
        f"- Candidate reclassifications (high-confidence identity "
        f"mismatch): {s['candidate_changes']:,}",
        f"- Uncertain -> review queue (excluded from strict "
        f"recommendations, raw values preserved): "
        f"{s['uncertain_review_queue']:,}",
        f"- Unchanged and certain: {s['unchanged']:,}",
        f"- Price/spec flagged (₹1, implausible floor, rotated/conflicting/"
        f"impossible spec values quarantined as unknown): "
        f"{s['price_or_spec_flagged']:,}",
        '',
        '## Per-category before/after candidate counts (validated records)',
        '',
        '| Category | Before | After candidates |',
        '|---|---:|---:|',
    ]
    for cat, counts in s['per_category_before_after'].items():
        if counts['before'] or counts['after']:
            lines.append(f"| {cat} | {counts['before']:,} | "
                         f"{counts['after']:,} |")
    expected = s.get(
        'expected_staging_counts_if_only_validated_candidates_applied')
    if expected:
        lines += [
            '',
            '## Expected staging counts if ONLY these candidates applied',
            '',
            'Inventory aggregate +/- validated candidate deltas only. '
            '**Not extrapolated**: unvalidated records are assumed '
            'unchanged, so this is the exact expected result of a '
            'sample-candidates-only migration, not a forecast for an '
            'all-record migration. Same-category type changes move no '
            'category count. Only categories with a non-zero delta are '
            'listed; every other category stays at its inventory count.',
            '',
            '| Category | Staging before | Delta | Expected after |',
            '|---|---:|---:|---:|',
        ]
        for cat, v in expected['per_category'].items():
            if v['delta']:
                lines.append(f"| {cat} | {v['before']:,} | "
                             f"{v['delta']:+,} | {v['after']:,} |")
        lines.append(f"| **Total** | **{expected['total_before']:,}** | "
                     f"**0** | **{expected['total_after']:,}** |")
    changes = [c for c in result['candidates'] if c['change']]
    if changes:
        lines += ['', '## Candidate changes (record-by-record)', '',
                  '| Record ID | Current | Candidate | Reason |',
                  '|---|---|---|---|']
        for c in changes:
            lines.append(
                f"| {c['id']} | {c['current_category']}"
                f"{'/' + c['current_type'] if c['current_type'] else ''} | "
                f"{c['candidate_category']}/{c['candidate_type']} | "
                f"{c['reason']} |")
    lines += [
        '',
        '## Migration impact, backup/rollback, approval gate',
        '',
        '- Impact if approved: only high-confidence candidate rows change '
        'category/type; uncertain rows move to the classification review '
        'queue and out of strict recommendations; ₹1/implausible prices '
        'and quarantined spec fields stay preserved as raw evidence, '
        'flagged, never repriced or guess-corrected. Original IDs, '
        'sources and raw values are retained for every row.',
        '- Backup: take a full staging DB snapshot/export (and record its '
        'checksum + row counts per category) before any write; keep the '
        'pre-migration manifest JSON alongside it. The dry-run SQL also '
        'snapshots product_classifications/categories/subcategories/'
        'departments into `*_backup_20261230` tables inside the '
        'transaction (failing if they already exist, so a prior backup '
        'is never overwritten).',
        '- Rollback: restore the snapshot, or replay the manifest in '
        'reverse (candidate -> current per record ID); verify per-category '
        'counts match the pre-migration counts exactly before reopening '
        'traffic. The rollback SQL derives the restored subcategory_id '
        'with the taxonomy classify() rule; rows whose original '
        'subcategory differed must be restored from the backup snapshot '
        'table instead (exact).',
        '- **Owner-approval gate: NO production (or staging) data change '
        'without separate explicit owner approval of this manifest, the '
        'error metrics below, and the backup/rollback plan.** This '
        'document and script perform no writes. The generated SQL is '
        'guarded dry-run (transaction aborted by a RAISE) unless '
        'regenerated with `--i-have-owner-approval`; even then the '
        'script never connects to a database -- a human runs the file '
        'or nobody does.',
        '- Dry-run SQL: per-record UPDATEs on product_classifications '
        '(category_id/subcategory_id/product_type/product_type_key, '
        'slug ids per backend/master.py ident() + taxonomy classify()), '
        'each guarded on the expected current category_id, with '
        'preflight/post-check count assertions against the expected '
        'counts above and a read-only verification block. '
        'fingerprint (name/currency hash) is unaffected; '
        'attributes_json is untouched and needs a category-attribute '
        'review after any reclassification.',
    ]
    if result.get('dry_run_sql_out'):
        lines.append(f"- Generated dry-run SQL: `{result['dry_run_sql_out']}`"
                     + (' (owner approval asserted at generation; '
                        'executable, still not run)'
                        if result.get('owner_approved') else
                        ' (guarded dry-run; running it changes nothing)'))
    if result.get('rollback_sql_out'):
        lines.append(f"- Generated rollback SQL: "
                     f"`{result['rollback_sql_out']}`")
    lines += [
        '',
        '## Error-metrics method (stratified human sample)',
        '',
        '- Draw a stratified random sample by category x candidate-action '
        '(change / uncertain / unchanged) x source dataset, minimum 30 '
        'rows per stratum or all rows if fewer; two reviewers label '
        'primary-item identity blind to the candidate; disagreements '
        'adjudicated.',
        '- Report per-stratum precision of candidate changes, false-change '
        'rate on unchanged rows, and uncertain-queue purity, each with '
        'Wilson 95% intervals; weight back to the full catalog only with '
        'the stratum sizes stated. Target: cross-category leakage = 0 on '
        'confirmed fixtures before any migration.',
        '- Never claim manual verification of all records: only the '
        'sample is human-reviewed; the rest is machine validation.',
        '',
        '## Repeated fingerprints / dedupe assessment',
        '',
        '- Audit evidence: 45,650 staging rows, 43,685 within-category '
        'distinct fingerprints, 1,965 repeated-fingerprint rows (not '
        'necessarily exact duplicates).',
        '- Fingerprint definition (backend/master.py): a normalized '
        'identity hash over the classified product (name/brand/category/'
        'type evidence) used to count distinct products; colour variants '
        'of one product share a shortlist slot via '
        'backend.identity.variant_key.',
        '- Dedupe rule: same fingerprint + same price/specs = duplicate '
        'candidate for review (keep one canonical row, preserve the rest '
        'as provenance); same fingerprint differing only by colour = '
        'variant, keep both, show one slot; same fingerprint differing '
        'by size/storage/model = distinct products, never merged. No '
        'row is deleted by this manifest.',
        '',
        '## Missing-data honesty',
        '',
        '- Staging: 6,362 missing brands, 36,432 missing ratings, review '
        'count missing for all 45,650 rows, ten ₹1 historical prices. '
        'Missing is unknown, not zero: no brand, rating, review count, '
        'spec or price is fabricated, and ₹1 rows are flagged, not '
        'repriced.',
        '- Six categories had zero normalized attributes in staging '
        '(Automotive, Baby Care, Services & Plans, Sports & Fitness, '
        'Tools & Hardware, Toys & Games); backend/category_schemas.py '
        'defines their explicit attribute contracts and marks them '
        'supported=False until attributes are populated.',
        '',
    ]
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--db', default=str(ROOT / 'catalog' / 'local.sqlite'),
                    help='sqlite catalog path (read-only)')
    ap.add_argument('--csv', help='record CSV or inventory aggregate CSV')
    ap.add_argument('--audit-md', help='audit markdown title-evidence sample')
    ap.add_argument('--json-out', help='write full JSON manifest here')
    ap.add_argument('--md-out', help='write markdown manifest doc here')
    ap.add_argument('--dry-run-sql-out',
                    help='write guarded dry-run migration SQL here '
                         '(text only; never executed)')
    ap.add_argument('--rollback-sql-out',
                    help='write guarded rollback SQL here (text only)')
    ap.add_argument('--i-have-owner-approval', action='store_true',
                    help='assert explicit owner approval: emit executable '
                         '(unguarded, committing) SQL instead of guarded '
                         'dry-run SQL. Still never connects/writes a DB.')
    args = ap.parse_args(argv)

    records, notes, aggregate = [], [], None
    db_records, note = load_db(args.db)
    records += db_records
    notes.append(note)
    if args.csv:
        csv_records, aggregate, note = load_csv(args.csv)
        records += csv_records
        notes.append(note)
    if args.audit_md:
        md_records, note = load_audit_md(args.audit_md)
        records += md_records
        notes.append(note)

    candidates = [candidate_for(r) for r in records]
    result = {'input_notes': notes, 'staging_total': STAGING_TOTAL,
              'inventory_aggregate': aggregate,
              'summary': summarize(records, candidates, aggregate),
              'candidates': candidates,
              'owner_approved': bool(args.i_have_owner_approval),
              'dry_run_sql_out': args.dry_run_sql_out,
              'rollback_sql_out': args.rollback_sql_out}
    if args.dry_run_sql_out:
        Path(args.dry_run_sql_out).write_text(
            render_dry_run_sql(candidates, aggregate,
                               args.i_have_owner_approval),
            encoding='utf-8')
        notes.append(
            f"dry-run SQL written to {args.dry_run_sql_out} "
            f"({'owner approval asserted; executable but NOT run'
               if args.i_have_owner_approval else
               'guarded dry-run; running it changes nothing'})")
    if args.rollback_sql_out:
        Path(args.rollback_sql_out).write_text(
            render_rollback_sql(candidates, aggregate,
                                args.i_have_owner_approval),
            encoding='utf-8')
        notes.append(f'rollback SQL written to {args.rollback_sql_out}')
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding='utf-8')
    if args.md_out:
        Path(args.md_out).write_text(render_markdown(result),
                                     encoding='utf-8')
    print(json.dumps({'input_notes': notes,
                      'summary': result['summary']},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
