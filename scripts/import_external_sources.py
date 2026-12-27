"""Source-specific, reproducible staging imports; never downloads files or contacts sellers.
Use explicit local SQLite for review-restricted sources. Raw archives stay outside git.
"""
import argparse,csv,hashlib,io,json,os,re,zipfile,collections
from pathlib import Path
from urllib.parse import urlparse
from backend import master,v3,evidence

FLIPKART={'dataset':'PromptCloudHQ/flipkart-products','author':'PromptCloud','dataset_name':'Flipkart Products','license':'CC BY-SA 4.0 (reported upstream; confirm redistribution rights before production)','snapshot':'2016 historical crawl','original_files':['flipkart_com-ecommerce_sample.csv'],'quality_status':'raw historical catalog; legacy HTTP image URLs not verified','metadata_notes':'Original source: https://www.kaggle.com/datasets/PromptCloudHQ/flipkart-products ; downloaded mirror: https://github.com/Alireza-AI79/e-commerce-product-categorization/blob/main/flipkart_com-ecommerce_sample.csv.zip ; no live price or image verification. Preserve attribution and share-alike requirements.'}
AMAZON_URL='https://www.kaggle.com/datasets/karkavelrajaj/amazon-sales-dataset'
AMAZON_LICENSE='CC BY-NC-SA 4.0 (reported upstream; non-commercial staging only)'
AMAZON_MIRROR='https://github.com/thanhmaitran/amazon-product-intelligence/blob/main/data/raw/amazon.csv'
def number(s):
 s=str(s or '').replace('₹','').replace(',','').strip()
 return master.num(s,.01)
def parsed_specs(raw):
 try:
  data=json.loads(re.sub(r'(?<=")\s*=>\s*',':',raw))['product_specification']
  return {str(v['key'])[:80]:str(v['value'])[:500] for v in data if isinstance(v,dict) and v.get('key') and v.get('value') is not None}
 except (ValueError,KeyError,TypeError):return {}
def flipkart(path):
 records=[];seen=set();stats=collections.Counter()
 with zipfile.ZipFile(path) as z:
  name='flipkart_com-ecommerce_sample.csv'
  if z.getinfo(name).file_size>80_000_000:raise ValueError('Unexpected oversized CSV')
  with z.open(name) as raw:
   for row in csv.DictReader(io.TextIOWrapper(raw,'utf-8-sig')):
    stats['raw_rows']+=1
    p=number(row['discounted_price']);identity=row['pid'].strip()
    if not p or not identity or not row['product_name'].strip():stats['skipped_invalid']+=1;continue
    if identity in seen:stats['skipped_duplicate_pid']+=1;continue
    seen.add(identity)
    try:categories=json.loads(row['product_category_tree']);cat=categories[0].split(' >> ')[0] if categories else 'Other'
    except (ValueError,IndexError,TypeError):cat='Other'
    try:urls=[x for x in json.loads(row['image'] or '[]') if isinstance(x,str) and x.startswith(('http://','https://'))]
    except (ValueError,TypeError):urls=[]
    stats['recorded_image_urls']+=len(urls)
    stats['products_with_raw_images']+=bool(urls)
    # Source has HTTP links only; preserve exact values. Upgrade only known marketplace
    # navigation URL to HTTPS, not obsolete image host links, and keep original URL.
    original=row['product_url']
    u=urlparse(original)
    purchase=original.replace('http://','https://',1) if u.scheme=='http' and u.hostname=='www.flipkart.com' else original
    rating=master.num(row.get('product_rating'),.01,5)
    rec={'original_id':identity,'original_file':name,'name':row['product_name'],'category':cat,'brand':row['brand'],'price':p,'currency':'INR','original_price':number(row['retail_price']),'rating':rating,'description':row['description'],'specs':parsed_specs(row['product_specifications']),'product_url':purchase,'original_product_url':original,'original_image_urls':urls,'original_category_tree':row['product_category_tree'],'last_updated':row.get('crawl_timestamp'),'images':[x for x in urls if master.safeurl(x)]}
    records.append(rec)
 for i in range(0,len(records),1000):master.import_records(records[i:i+1000],FLIPKART)
 stats['integrated_products']=len(records)
 return dict(stats)
def asin(url):
 try:
  u=urlparse(url)
  if u.hostname not in ('amazon.in','www.amazon.in'):return None
  m=re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})(?:/|$)',u.path,re.I)
  return m[1].upper() if m else None
 except (TypeError,ValueError):return None
def sanitize_review(text):
 # Remove embedded URLs and obvious contact details; never import user IDs or names.
 t=re.sub(r'https?://\S+','[link removed]',text)
 t=re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b','[email removed]',t)
 t=re.sub(r'(?<!\w)(?:\+91[- ]?)?\d{10}(?!\w)','[phone removed]',t)
 return t.strip()
def amazon(path):
 if os.getenv('DATABASE_URL'):raise ValueError('Restricted review source is for local non-commercial validation only')
 with master.transaction() as c:rows=master.q(c,'SELECT p.id,po.product_url FROM products p JOIN product_offers po ON p.id=po.product_id WHERE po.product_url IS NOT NULL').fetchall()
 matches=collections.defaultdict(list)
 for pid,url in rows:
  if a:=asin(url):matches[a].append(pid)
 stats=collections.Counter();products=set();images=[];reviews=[];bundles=[];unique=set()
 with open(path,encoding='utf-8-sig',newline='') as f:
  for row in csv.DictReader(f):
   stats['raw_rows']+=1
   key=row['product_id'].upper().strip()
   if key not in matches:continue
   stats['matched_rows']+=1;products.add(key)
   # ASIN is exact marketplace identity. Do not overwrite historical prices/ratings.
   text=sanitize_review(row.get('review_content',''))
   ids=set(x.strip() for x in row.get('review_id','').split(',') if x.strip())
   for pid in matches[key]:
    source={'product_id':pid,'source_url':AMAZON_URL,'author':'karkavelrajaj (Kaggle uploader)','license':AMAZON_LICENSE}
    if master.safeurl(row.get('img_link')):images.append({**source,'image_url':row['img_link']})
    if not text or not ids or (pid,text) in unique:continue
    unique.add((pid,text))
    if len(ids)==1 and len(text)<=4000:reviews.append({**source,'review_text':text})
    elif 2<=len(ids)<=1000 and len(text)<=16000:bundles.append({**source,'review_text':text,'reported_ids':len(ids)})
    else:stats['review_rows_skipped']+=1
 stats['matched_distinct_asins']=len(products);stats['matched_catalog_ids']=len({i for k in products for i in matches[k]})
 evidence.import_manifest(evidence.Manifest.model_validate({'image_links':images,'reviews':reviews,'review_bundles':bundles}),Path(path).parent)
 stats.update(evidence.counts());return dict(stats)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('kind',choices=['flipkart','amazon']);p.add_argument('file',type=Path);p.add_argument('--confirm-source-rights',action='store_true');p.add_argument('--allow-postgres',action='store_true');p.add_argument('--noncommercial-local-only',action='store_true');p.add_argument('--report',type=Path)
 a=p.parse_args()
 if not a.confirm_source_rights:raise SystemExit('Confirm original dataset rights, attribution and purpose first')
 if os.getenv('DATABASE_URL') and not a.allow_postgres:raise SystemExit('Explicit staged owner connection required')
 if not os.getenv('DATABASE_URL') and not os.getenv('SQLITE_FILE'):raise SystemExit('Specify an isolated SQLITE_FILE')
 if a.kind=='amazon' and (os.getenv('DATABASE_URL') or not a.noncommercial_local_only):raise SystemExit('Amazon review source is restricted: only --noncommercial-local-only with isolated SQLite')
 if not master.ready():raise SystemExit('Master catalog required')
 v3.ensure_schema()
 result=(flipkart if a.kind=='flipkart' else amazon)(a.file)
 result.update({'source':FLIPKART['metadata_notes'] if a.kind=='flipkart' else AMAZON_URL,'mirror':AMAZON_MIRROR if a.kind=='amazon' else None,'file_sha256':hashlib.file_digest(a.file.open('rb'),'sha256').hexdigest(),'mode':'local staging' if not os.getenv('DATABASE_URL') else 'owner-approved staging'})
 if a.report:a.report.write_text(json.dumps(result,indent=2))
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
