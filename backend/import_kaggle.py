"""Reproducible importer. Downloads only the listed public datasets, not every Kaggle dataset."""
import argparse,csv,io,json,subprocess,zipfile,re,os,tempfile
from pathlib import Path
from backend.catalog import ROOT,product,category,clean,load_file
# Dataset licenses recorded from Kaggle's dataset metadata.
SOURCES=[
 ('vibishjoe/2026-laptop-prices-and-specifications-in16k-items','MIT','2026 dataset edition','laptops'),
 ('promptcloud/flipkart-products-dataset','CC0 1.0','2019-11','flipkart'),
 ('shrutiambekar/smartphone-specifications-and-prices-in-india','CC0 1.0','2023-04','phones'),
 ('shivamb/fashion-clothing-products-catalog','CC0 1.0','2021-12','fashion'),
 ('sanskar21072005/amazon-best-sellers-2025','CC0 1.0','2025-08','best'),
 ('prothomeshmistry/amazon-electronics-and-accessories-2025','MIT','2025-10','electronics'),
]
def normalized(spec, download_dir):
 slug,license_,date,kind=spec
 z=zipfile.ZipFile(download_dir/(slug.split('/')[1]+'.zip'))
 for f in z.namelist():
  if not f.lower().endswith('.csv') or (kind=='laptops' and f!='laptops_cleaned.csv'):continue
  with z.open(f) as b:
   for r in csv.DictReader(io.TextIOWrapper(b,encoding='utf-8-sig',errors='replace')):
    p=None
    if kind=='laptops':
     p=product(slug,license_,date,r.get('name'),r.get('price'),'Laptops',r.get('brand'),{k:r.get(k) for k in ['cpu_name','gpu_name','battery_info','ram_gb','storage_gb','weight_kg','screen_size_inches','refresh_rate_hz','primary_use_case','display_type','os']},url=r.get('url'))
    elif kind=='flipkart':
     n=r.get('Product Title',''); cat=clean(r.get('Bb Category'),80) or category(n)
     p=product(slug,license_,date,n,r.get('Price'),cat,r.get('Brand'),{'catalog_category':r.get('Bb Category'),'pack_size':r.get('Quantity Or Pack Size')},source_id=r.get('Uniq Id'))
    elif kind=='phones':
     p=product(slug,license_,date,r.get('model'),r.get('price'),'Smartphones',specs={k:r.get(k) for k in ['sim','processor','ram','battery','display','camera','card','os']},rating=None)
    elif kind=='fashion':
     p=product(slug,license_,date,r.get('ProductName'),r.get('Price (INR)'),'Fashion & Accessories',r.get('ProductBrand'),{'gender':r.get('Gender'),'color':r.get('PrimaryColor')},source_id=r.get('ProductID'))
    elif kind=='best' and r.get('country')=='IN':
     n=r.get('product_title','');p=product(slug,license_,date,n,r.get('product_price'),category(n),source_id=r.get('asin'),rating=r.get('product_star_rating'))
    elif kind=='electronics':
     n=r.get('Product_Name','');p=product(slug,license_,date,n,r.get('Price'),category(n),source_id=r.get('ASIN'),rating=r.get('Rating'),url=('https://www.amazon.in/dp/'+r['ASIN']) if re.fullmatch(r'[A-Z0-9]{10}',r.get('ASIN','')) else '')
    if p:yield p
def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('--download-dir',type=Path,default=ROOT/'catalog'/'downloads')
 parser.add_argument('--offline',action='store_true')
 parser.add_argument('--import-db',action='store_true')
 parser.add_argument('--allow-postgres',action='store_true',help='Explicit consent to write to configured PostgreSQL')
 args=parser.parse_args()
 if args.import_db and os.getenv('DATABASE_URL') and not args.allow_postgres:
  parser.error('Refusing a PostgreSQL catalog write. Use a local staging database or explicitly provide --allow-postgres.')
 args.download_dir.mkdir(parents=True,exist_ok=True)
 output=ROOT/'catalog'/'products.jsonl';seen=set();counts={}
 temporary=None
 try:
  with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=output.parent,delete=False) as out:
   temporary=Path(out.name)
   for spec in SOURCES:
    slug=spec[0];path=args.download_dir/(slug.split('/')[1]+'.zip')
    if not args.offline:
     download=path.with_suffix('.download')
     subprocess.run(['curl','--fail','-sSL','--max-time','120','https://www.kaggle.com/api/v1/datasets/download/'+slug,'-o',str(download)],check=True)
     with zipfile.ZipFile(download) as z:
      if z.testzip():raise ValueError('Corrupt dataset: '+slug)
     download.replace(path)
    num=0
    for p in normalized(spec,args.download_dir):
     key=(p['name'].casefold(),p['category'],p['price'],p['currency'])
     if key in seen:continue
     seen.add(key);out.write(json.dumps(p,ensure_ascii=False)+'\n');num+=1
    if not num:raise ValueError('No valid new records from '+slug+'; existing catalog preserved')
    counts[slug]=num
  temporary.replace(output)
  (ROOT/'catalog'/'sources.json').write_text(json.dumps([{'dataset':s[0],'license':s[1],'snapshot':s[2],'imported':counts[s[0]]} for s in SOURCES],indent=2))
  print(counts,'total',sum(counts.values()))
  if args.import_db:print('Database rows',load_file(output))
 finally:
  if temporary and temporary.exists():temporary.unlink()

if __name__=='__main__':main()
