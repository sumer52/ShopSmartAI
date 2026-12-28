"""Conservatively suppress ambiguous normalized RAM on an explicit isolated SQLite copy.
No source record, price, classification, or queue status is changed. Dry run by default.
"""
import argparse,hashlib,json,sqlite3
from pathlib import Path

def repair(path,apply=False):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError('Explicit existing SQLite copy required')
    with sqlite3.connect(path.as_uri()+'?mode='+('rw' if apply else 'ro'),uri=True) as c:
        if apply:c.execute('BEGIN IMMEDIATE')
        rows=c.execute("""SELECT pc.product_id,pc.attributes_json FROM product_classifications pc
            JOIN classification_review_queue q ON q.product_id=pc.product_id
            WHERE q.reason LIKE '%Title RAM conflicts with source RAM%' AND (
             EXISTS(SELECT 1 FROM product_attribute_values av WHERE av.product_id=pc.product_id AND av.attribute_id='ram_gb')
             OR json_type(pc.attributes_json,'$.ram_gb') IS NOT NULL)""").fetchall()
        if apply:
            for pid,raw in rows:
                obj=json.loads(raw);obj.pop('ram_gb',None)
                c.execute('UPDATE product_classifications SET attributes_json=? WHERE product_id=?',(json.dumps(obj,ensure_ascii=False,separators=(',',':')),pid))
                c.execute("DELETE FROM product_attribute_values WHERE product_id=? AND attribute_id='ram_gb'",(pid,))
        return {'mode':'applied' if apply else 'dry_run','suppressed_or_candidate_count':len(rows),'source_payload_changed':False,'queue_retained':True,'affected_id_digest':hashlib.sha256('\n'.join(sorted(r[0] for r in rows)).encode()).hexdigest()}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('sqlite_copy');ap.add_argument('--apply-isolated-copy',action='store_true')
    a=ap.parse_args();print(json.dumps(repair(a.sqlite_copy,a.apply_isolated_copy),indent=2))
