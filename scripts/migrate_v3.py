"""Owner-only additive V3 migration. Never execute against production by accident."""
import argparse,os
from backend import v3,master
def main():
 p=argparse.ArgumentParser();p.add_argument('--allow-postgres',action='store_true');a=p.parse_args()
 if os.getenv('DATABASE_URL') and not a.allow_postgres:raise SystemExit('Explicit --allow-postgres required; first test on staging.')
 if not master.ready():raise SystemExit('Apply the v0.5 master schema first.')
 v3.ensure_schema()
 print('V3 additive schema version:',v3.schema_ready())
if __name__=='__main__':main()
