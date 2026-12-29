"""Validate public dataset facts only, separately from current merchant feeds.
Source publication date is not treated as a verified price-observation date.
No ratings, review text, images, marketing descriptions, availability or affiliate links.
"""
import argparse,csv,hashlib,io,json,math,os,re,zipfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urlunsplit
from backend.purchase import retailer_link
from backend import master

SOURCES={
 'phones':('devsubhash/flipkart-mobiles-dataset','2022-03-20','Flipkart_Mobiles.csv','Smartphones'),
 'laptops':('mrmars1010/flipkart-product-datalaptops','2024-08-11','Flipkart-Laptops.xlsx','Laptops')}
def fact(v,limit=300):
 if v is None:return None
 s=' '.join(str(v).split())
 return s[:limit] if s and s.lower() not in {'nil','nan','none','null','not available','n/a','-'} else None
def money(v):
 try:
  x=float(str(v).replace(',','').replace('₹','').strip())
  return x if math.isfinite(x) and 0<x<=1e7 else None
 except (ValueError,TypeError):return None
def norm(s):return (s or '').casefold().strip()
def memory(v):
 s=fact(v,30)
 return s.upper() if s and re.fullmatch(r'\d+(?:\.\d+)?\s*(?:MB|GB|TB)',s,re.I) else None
def sku_link(s,sku):
 if not s or not retailer_link(s):return None
 u=urlsplit(s)
 if parse_qs(u.query).get('pid')!=[sku]:return None
 return urlunsplit((u.scheme,u.netloc,u.path,'pid='+sku,''))
def read(kind,path):
 ref,date,filename,category=SOURCES[kind];data=Path(path).read_bytes()
 source={'source_id':kind+'-flipkart-'+date,'source_url':'https://www.kaggle.com/datasets/'+ref,'license':'CC0 (dataset uploader declaration)','published_on':date,'archive_sha256':hashlib.sha256(data).hexdigest(),'rights_note':'Historical factual attributes only. No retailer authorization, live price, availability, images, descriptions or individual reviews asserted.'}
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  if kind=='phones':records=list(csv.DictReader(io.StringIO(z.read(filename).decode('utf-8-sig'))))
  else:
   import openpyxl
   wb=openpyxl.load_workbook(io.BytesIO(z.read(filename)),read_only=True,data_only=True)
   rows=wb.active.values;cols=next(rows);records=[dict(zip(cols,r)) for r in rows];wb.close()
 variants={};invalid=duplicates=conflicts=0
 for r in records:
  row=dict(source_id=source['source_id'],category=category,external_id=None,name=None,brand=None,model=None,colour=None,ram=None,storage=None,historical_price=None,original_price=None,currency='INR',product_url=None)
  if kind=='phones':
   row.update(brand=fact(r['Brand'],100),model=fact(r['Model'],150),colour=fact(r['Color'],100),ram=memory(r['Memory']),storage=memory(r['Storage']),historical_price=money(r['Selling Price']),original_price=money(r['Original Price']))
   if not row['brand'] or not row['model'] or not row['storage'] or not row['ram'] or not row['colour']:invalid+=1;continue
   row['name']=row['brand']+' '+row['model']
   identity='|'.join(norm(row[k]) for k in ('brand','model','colour','ram','storage'))
  else:
   sku=fact(r['ProductID'],150);name=fact(r['Product Name']);link=sku_link(fact(r['Link'],2000),sku)
   if not sku or not re.fullmatch('[A-Z0-9]{16}',sku) or not name or not link:invalid+=1;continue
   row.update(external_id=sku,name=name,product_url=link,historical_price=money(r['Discount price']),original_price=money(r['Actual price']))
   identity=sku
  if row['original_price'] and row['historical_price'] and row['original_price']<row['historical_price']:row['original_price']=None
  key=hashlib.sha256(identity.encode()).hexdigest();row['variant_key']=key
  if key in variants:
   duplicates+=1
   # Ambiguous differences are nulled instead of arbitrarily selecting a price.
   old=variants[key]
   for k in ('historical_price','original_price','product_url'):
    if old[k]!=row[k]:old[k]=None;conflicts+=1
   continue
  variants[key]=row
 return source,list(variants.values()),{'source_rows':len(records),'unique_variants':len(variants),'invalid_rows':invalid,'duplicates':duplicates,'conflicting_fields_nulled':conflicts,'with_historical_price':sum(r['historical_price'] is not None for r in variants.values()),'with_source_product_url':sum(bool(r['product_url']) for r in variants.values())}

def main():
 p=argparse.ArgumentParser();p.add_argument('--phones',required=True);p.add_argument('--laptops',required=True);p.add_argument('--output',required=True);p.add_argument('--apply',action='store_true');p.add_argument('--confirm-source-rights',action='store_true');p.add_argument('--allow-postgres',action='store_true');a=p.parse_args()
 if a.apply and not a.confirm_source_rights:p.error('Explicit source rights confirmation is required to apply')
 if a.apply and os.getenv('DATABASE_URL') and not a.allow_postgres:p.error('PostgreSQL writes require explicit --allow-postgres')
 result={'sources':[],'variants':[],'metrics':{}}
 for kind in SOURCES:
  source,rows,metrics=read(kind,getattr(a,kind));result['sources'].append(source);result['variants'].extend(rows);result['metrics'][kind]=metrics
 Path(a.output).write_text(json.dumps(result,ensure_ascii=False))
 if a.apply:
  with master.transaction() as c:
   for s in Path('backend/migrations/v45_historical_archive.sql').read_text().split(';'):
    if s.strip():c.execute(s)
   for table,rows in [('retailer_archive_sources_v45',result['sources']),('retailer_archive_variants_v45',result['variants'])]:
    fields=list(rows[0]);master.many(c,'INSERT INTO '+table+' ('+','.join(fields)+') VALUES ('+','.join('?' for _ in fields)+') ON CONFLICT DO NOTHING',[tuple(r[k] for k in fields) for r in rows])
 print(json.dumps(result['metrics'],indent=2))
if __name__=='__main__':main()
