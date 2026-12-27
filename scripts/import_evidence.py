"""Owner-operated import of licensed, exact-product source evidence. No URL fetching."""
import argparse,os
from pathlib import Path
from backend import evidence,v3,master
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('manifest',type=Path);p.add_argument('--allow-postgres',action='store_true');p.add_argument('--confirm-source-rights',action='store_true')
 a=p.parse_args()
 if not a.confirm_source_rights:raise SystemExit('Confirm the evidence license and exact product identity using --confirm-source-rights')
 if os.getenv('DATABASE_URL') and not a.allow_postgres:raise SystemExit('Explicit --allow-postgres required; test on staging first')
 if not master.ready():raise SystemExit('Import actual product catalog first')
 if a.manifest.stat().st_size>32_000_000:raise SystemExit('Manifest too large')
 v3.ensure_schema()
 m=evidence.Manifest.model_validate_json(a.manifest.read_text())
 print(evidence.import_manifest(m,a.manifest.parent))
if __name__=='__main__':main()
