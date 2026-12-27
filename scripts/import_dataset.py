"""Incrementally import a local Kaggle CSV using a column mapping, no rebuild.
Example:
  python -m scripts.import_dataset products.csv --dataset account/slug --license MIT \
    --snapshot 2026-01 --currency INR --mapping mapping.json
Mapping JSON maps canonical fields to original CSV column names. Unmapped columns
are retained as attributes, not guessed into price/rating fields. Never import unverified data.
"""
import argparse,csv,json,os
from pathlib import Path
from backend import master
FIELDS={'name','price','category','brand','currency','manufacturer','model','description','original_price','discount','rating','review_count','seller','availability','warranty','product_url','original_id','last_updated','image'}
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('csv',type=Path);ap.add_argument('--dataset',required=True);ap.add_argument('--license',required=True)
 ap.add_argument('--snapshot',required=True);ap.add_argument('--mapping',type=Path,required=True);ap.add_argument('--name');ap.add_argument('--author')
 ap.add_argument('--currency');ap.add_argument('--allow-postgres',action='store_true');args=ap.parse_args()
 if os.getenv('DATABASE_URL') and not args.allow_postgres:ap.error('PostgreSQL writes require --allow-postgres')
 mapping=json.loads(args.mapping.read_text())
 if not {'name','price'}<=mapping.keys() or not set(mapping)<=FIELDS:ap.error('Map name and price; use supported canonical fields')
 if not args.currency and 'currency' not in mapping:ap.error('Supply the original currency explicitly')
 meta={'dataset':args.dataset,'license':args.license,'snapshot':args.snapshot,'original_files':[args.csv.name],'dataset_name':args.name or args.dataset,'author':args.author or args.dataset.split('/')[0],'quality_status':'local raw CSV; explicit mapping','metadata_notes':'File imported by administrator; source/license/edition supplied by administrator.'}
 count=reject=0;batch=[]
 with args.csv.open(encoding='utf-8-sig',newline='') as fh:
  reader=csv.DictReader(fh)
  if not reader.fieldnames or not set(mapping.values())<=set(reader.fieldnames):ap.error('Mapped columns not present in CSV')
  for raw in reader:
   p={k:raw.get(v) for k,v in mapping.items()};p['currency']=p.get('currency') or args.currency
   if not p.get('name') or master.num(p.get('price'),.01) is None or not p.get('currency'):reject+=1;continue
   if p.get('image'):p['images']=[p.pop('image')]
   p['original_file']=args.csv.name
   p['specs']={k:v for k,v in raw.items() if k and k not in mapping.values() and v is not None and v.strip()}
   batch.append(p)
   if len(batch)==1000:count+=master.import_records(batch,meta)['imported'];batch=[]
  if batch:count+=master.import_records(batch,meta)['imported']
 print(json.dumps({'dataset':args.dataset,'imported_or_updated':count,'rejected':reject,'source_file':args.csv.name}))
if __name__=='__main__':main()
