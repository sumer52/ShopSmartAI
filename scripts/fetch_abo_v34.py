"""Reproduce the bounded official ABO evidence download, outside the repository.
No product or customer data is sent; fetches fixed public AWS objects only.
"""
import argparse,csv,gzip,hashlib,json,re,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scripts.import_verified_media_v34 import PRODUCTS
BASE='https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/'

def fetch(root,key,dest,cap):
 p=root/dest
 if p.is_file() and 0<p.stat().st_size<=cap:return
 p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_suffix(p.suffix+'.part')
 try:
  total=0
  with urllib.request.urlopen(BASE+key,timeout=60) as r,tmp.open('wb') as f:
   while chunk:=r.read(1024*128):
    total+=len(chunk)
    if total>cap:raise ValueError('Source exceeds configured limit')
    f.write(chunk)
  if not total:raise ValueError('Empty source file')
  tmp.replace(p)
 finally:tmp.unlink(missing_ok=True)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('--confirm-source-rights',action='store_true');a=p.parse_args()
 if not a.confirm_source_rights:raise SystemExit('Review official ABO CC BY 4.0 attribution and confirm')
 a.root.mkdir(parents=True,exist_ok=True)
 jobs=[('listings/metadata/listings_'+i+'.json.gz','listings/listings_'+i+'.json.gz',22_000_000) for i in '0123456789abcdef']
 jobs.extend([('images/metadata/images.csv.gz','images.csv.gz',12_000_000),('LICENSE-CC-BY-4.0.txt','LICENSE-CC-BY-4.0.txt',100_000)])
 with ThreadPoolExecutor(max_workers=5) as e:list(e.map(lambda j:fetch(a.root,*j),jobs))
 ids=set()
 for f in sorted((a.root/'listings').glob('listings_*.json.gz')):
  with gzip.open(f,'rt') as src:
   for line in src:
    r=json.loads(line)
    if r.get('item_id') in PRODUCTS:ids.update([r['main_image_id'],*r.get('other_image_id',[])])
 with gzip.open(a.root/'images.csv.gz','rt') as f:
  paths={r['image_id']:r['path'] for r in csv.DictReader(f) if r['image_id'] in ids}
 if set(paths)!=ids:raise ValueError('Missing photo metadata')
 for i,path in paths.items():
  if not re.fullmatch(r'[\w+\-]{1,80}',i) or not re.fullmatch(r'[0-9a-f]{2}/[0-9a-f]+\.jpg',path):raise ValueError('Unexpected source image filename')
 jobs=[('images/small/'+path,'photos/'+i+'.jpg',2_000_000) for i,path in paths.items()]
 with ThreadPoolExecutor(max_workers=5) as e:list(e.map(lambda j:fetch(a.root,*j),jobs))
 print('Downloaded/retained',len(paths),'distinct source photos from official ABO')
if __name__=='__main__':main()
