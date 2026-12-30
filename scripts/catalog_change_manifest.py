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

Usage:
  python3 scripts/catalog_change_manifest.py [--db PATH] [--csv PATH]
      [--audit-md PATH] [--json-out PATH] [--md-out PATH]
Default output: JSON summary + per-record candidates on stdout.
"""
import argparse
import csv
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


def summarize(records, candidates):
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
    }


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
        'pre-migration manifest JSON alongside it.',
        '- Rollback: restore the snapshot, or replay the manifest in '
        'reverse (candidate -> current per record ID); verify per-category '
        'counts match the pre-migration counts exactly before reopening '
        'traffic.',
        '- **Owner-approval gate: NO production (or staging) data change '
        'without separate explicit owner approval of this manifest, the '
        'error metrics below, and the backup/rollback plan.** This '
        'document and script perform no writes.',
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
              'summary': summarize(records, candidates),
              'candidates': candidates}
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
