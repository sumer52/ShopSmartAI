"""Normalized, incremental shopping catalog. All recommendations resolve to stored IDs."""
import copy, collections, hashlib, json, logging, math, os, re, time, uuid, threading
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse
from backend.session_security import guard_epoch,SessionMissing
from backend.catalog import ROOT, adapt, transaction, init, connect, _release, register_cache_invalidator, clear_stats_cache
from backend.taxonomy import classify,extract,slug,norm,UNIT,unit_for,quality_flags
from backend.product_search import words, tokens, match_score
VERSION='1.6'
# --- Performance infrastructure (staging P1, 2026-12-30) -------------------
# Laptop-scale queries used to fetch full payload records for every match
# (15k+ rows), re-run identity classification per row, and repeat that
# work independently for search + facets + count + chat with no
# coalescing, so concurrent requests stampeded a 512MB instance into
# 502s. The fixes: light-column candidate pools shared through a bounded
# TTL cache, per-key request coalescing, a heavy-work concurrency gate,
# long cache TTLs, and slow-operation timing logs (operation + row
# count only, never query text or secrets).
#
# TTL rationale (2026-12-30 cold-chat pass, free single-worker Render):
# the catalog is a static historical archive -- prices/stock are
# labelled unverified and rows change only on import/migration/
# evidence/review ingest, every one of which calls clear_cache()
# (generation bump below). A 180s pool TTL meant the startup prewarm
# expired ~3 minutes after deploy, so the first distinct chat paid
# the full multi-pass scan again (live HP 8.88s, Dell 6.19s, while
# prewarmed q=laptop was 0.29s). Defaults are therefore pool/browse/
# facet/count 1800s and recommend/rank 900s (rank also reflects
# review evidence, so it refreshes sooner, recomputing from the
# still-cached pool). Stale risk: a catalog write that bypasses the
# in-process hooks (direct SQL against Neon, another process) is
# visible only after the TTL or a restart/clear_cache(); operators
# doing that must restart the service or lower the TTL env knobs.
#
# Memory bound (staging P1, 2026-12-30): PR #12 (1800s TTLs + identity
# flags + derived LRU) crash-looped the free 512MB instance within a
# minute of going live -- restarts every 1-2 min, health 200/502, chats
# 502 -- while prewarm built two annotated pools (Laptops 17,031 +
# q=laptop 15,713 rows) plus browse/sorted/recommend entries. Synthetic
# profile of one annotated 17k with-attrs pool: rows ~2.9KB/row plus
# annotation ~5.1KB/row retained, mostly title-keyed classifier lru
# caches (token frozensets, primary-identity tuples) and _attr_items;
# two pools alone took RSS to ~314MB before browse/sorted/derived and
# concurrent-request transients. Mitigated live by env
# (SHOPSMART_WARM_CACHE=0, SHOPSMART_DERIVED_POOL_MAX_ROWS=0); the code
# defaults below are now sized so the env mitigation is not load-
# bearing: classifier caches capped (backend/identity.py,
# product_search.py), base pool <=2 entries/<=20k rows total, derived
# LRU <=2/<=12k, browse/sorted entry caps, prewarm = largest-category
# facets+browse only behind an RSS guard, heavy-work concurrency 1.
# Every bound stays env-tunable for a larger instance.
_perf=logging.getLogger('shopsmart.perf')
def _ttl(env,default):
 try:return max(5.0,float(os.getenv(env,default)))
 except (TypeError,ValueError):return float(default)
def _ttl_chain(envs,default):
 for env in envs:
  if os.getenv(env):return _ttl(env,default)
 return float(default)
def _pool_ttl():return _ttl('SHOPSMART_POOL_TTL_S',1800)
def _cache_ttl():return _ttl('SHOPSMART_CACHE_TTL_S',1800)
def _rank_ttl():return _ttl('SHOPSMART_RANK_TTL_S',900)
def _count_ttl():
 return _ttl_chain(('SHOPSMART_COUNT_TTL_S','SHOPSMART_POOL_TTL_S'),1800)
def _env_int(env,default,lo,hi):
 try:return max(lo,min(hi,int(os.getenv(env,default))))
 except (TypeError,ValueError):return default
# Cache generation: bumped by clear_cache() and embedded in every
# cache key, so a computation that started before an import/migration
# invalidation cannot repopulate a cache with pre-import rows when it
# finishes afterwards -- its entry lands under the old generation and
# is never looked up again (bounded caches evict it).
_cache_generation=[0]
_generation_lock=threading.Lock()
_ready_cache={}
_categories_cache={};_categories_lock=threading.Lock()
_subcategories_cache={};_subcategories_lock=threading.Lock()
def _log_slow(op,start,rows=None):
 ms=(time.monotonic()-start)*1000
 if ms>=500:_perf.info('slow_op op=%s ms=%.0f rows=%s',op,ms,rows)
# Default 1 (was 2): on the free single-worker instance a second
# concurrent heavy pass (prewarm racing a chat) doubles the transient
# 17k-row copy/scoring footprint; queueing is cheaper than OOM.
# SHOPSMART_HEAVY_CONCURRENCY raises it on a larger instance.
_heavy_sem=threading.BoundedSemaphore(max(1,min(4,int(os.getenv('SHOPSMART_HEAVY_CONCURRENCY','1') or 1))))
_heavy_local=threading.local()
@contextmanager
def _heavy_gate():
 depth=getattr(_heavy_local,'depth',0)
 if depth:
  _heavy_local.depth=depth+1
  try:yield
  finally:_heavy_local.depth=depth
  return
 with _heavy_sem:
  _heavy_local.depth=1
  try:yield
  finally:_heavy_local.depth=0
def _stripes():return [threading.Lock() for _ in range(16)]
_categories_stripes=_stripes();_subcategories_stripes=_stripes()
def _cached(cache,lock,stripes,key,ttl,compute,max_entries,copy_fn=lambda v:v,cache_if=None):
 # Per-key coalescing: concurrent identical requests wait for the one
 # computation instead of each scanning the catalog (stampede guard).
 stripe=stripes[int(hashlib.sha256(repr(key).encode()).hexdigest()[:8],16)%len(stripes)]
 with stripe:
  with lock:
   hit=cache.get(key)
   if hit and time.monotonic()-hit[0]<ttl:return copy_fn(hit[1])
  with _heavy_gate():result=compute()
  if cache_if is None or cache_if(result):
   with lock:
    while len(cache)>=max_entries:cache.pop(next(iter(cache)))
    cache[key]=(time.monotonic(),result)
  return copy_fn(result)
def _db_key():
 return (os.getenv('SQLITE_FILE',''),hashlib.sha256(os.getenv('DATABASE_URL','').encode()).hexdigest(),_cache_generation[0])
def now():return datetime.now(timezone.utc).isoformat()
def j(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def q(c,sql,args=()):return c.execute(adapt(sql),args)
def many(c,sql,rows):
 if rows:c.cursor().executemany(adapt(sql),rows)
def ident(s):return slug(s) or hashlib.sha256(str(s).encode()).hexdigest()[:16]
def safeurl(s):
 try:
  v=urlparse(s or '')
  return s if v.scheme=='https' and v.hostname and not v.username and not v.password and len(s)<=2000 else None
 except (ValueError,TypeError):return None
def num(v,lo=0,hi=1e7):
 try:
  x=float(v)
  return x if math.isfinite(x) and lo<=x<=hi else None
 except (ValueError,TypeError):return None
def source_id(url):
 prefix='https://www.kaggle.com/datasets/'
 if not isinstance(url,str) or not url.startswith(prefix) or not re.fullmatch('[A-Za-z0-9_-]+/[A-Za-z0-9_-]+',url[len(prefix):].rstrip('/')):raise ValueError('A valid Kaggle dataset URL is required')
 return url[len(prefix):].rstrip('/')
def create_schema(c):
 for sql in (Path(__file__).with_name('master_schema.sql')).read_text().split(';'):
  if sql.strip():c.execute(sql)
 if os.getenv('DATABASE_URL'):
  c.execute("CREATE INDEX IF NOT EXISTS master_search_fts ON products USING GIN (to_tsvector('simple', search_text))")
 else:
  # FTS table is maintained transactionally for imports. Prefix model searches still use the precise matcher.
  c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS master_fts USING fts5(product_id UNINDEXED, title, tokenize='unicode61')")
def ready():
 # Positive result cached per DB+generation: chat target resolution
 # calls ready() several times per turn and each call was a DB
 # round-trip. False is never cached, so a just-migrated catalog is
 # picked up immediately; clear_cache() (import/migration) resets it.
 key=_db_key()
 if _ready_cache.get(key):return True
 try:
  with transaction(readonly=True) as c:ok=bool(q(c,'SELECT version FROM master_schema_version WHERE version=?',(VERSION,)).fetchone())
 except Exception:return False
 if ok:_ready_cache[key]=True
 return ok

# Brand labels in this list are used only when explicitly present at the start of a title.
# Source-supplied brand always wins. Brand evidence is visible.
TITLE_BRANDS=['OnePlus','Apple','Samsung','Google','Xiaomi','Redmi','Realme','POCO','Vivo','OPPO','Motorola','Nokia','Honor','Huawei','iQOO','Infinix','Tecno','Nothing','Sony','LG','TCL','Hisense','Panasonic','Philips','Acer','Asus','Dell','HP','Lenovo','MSI','Microsoft','JBL','boAt','Noise','Fire-Boltt','Sennheiser','Bose','Logitech','Canon','Nikon','Fossil','Casio','Titan','Timex','Fastrack','Nike','Adidas','Puma','Reebok','Kaspersky','K7','Whirlpool','Haier','Bosch','IFB','Godrej','Voltas','Daikin','Blue Star','Havells','Bajaj','Prestige','Wonderchef','Butterfly','Portronics','Ambrane','Anker','SanDisk','Seagate','Western Digital','Kingston','Razer','Zebronics','TP-Link','D-Link']
def known_brand(p,brand_names):
 from backend.identity import normalize_brand
 b=str(p.get('brand') or '').strip()
 if b and norm(b) not in ('unknown','nan','none','null','not available','n/a','generic'):
  normalized=normalize_brand(b)
  return (normalized,'source column') if normalized else (None,None)
 title=norm(p['name'])
 # Match documented brands from source records or explicitly written brand labels.
 for candidate in brand_names.get(title.split(' ')[0],()):
  if title==norm(candidate) or title.startswith(norm(candidate)+' ') or title.startswith(norm(candidate)+'-'):
   return candidate,'title prefix'
 return None,None

def dataset_row(meta,stamp):
 ds=meta['dataset'];url='https://www.kaggle.com/datasets/'+ds
 source_id(url)
 # The retained manifest records exact slugs, account handles and licenses, not verified display names.
 return (ds,url,meta.get('author') or ds.split('/')[0],meta.get('dataset_name') or ds,meta.get('license'),meta.get('snapshot'),j(meta.get('original_files',[])),stamp,meta.get('quality_status','normalized archive; partial fields'),meta.get('metadata_notes','Kaggle account handle and slug from retained manifest; raw file list and full original-row counts unavailable.'))
def _metadata(p,attrs):
 r=num(p.get('rating'),0.01,5); reviews=num(p.get('review_count') if p.get('review_count') is not None else p.get('specs',{}).get('review_count'),0,1e9)
 orig=num(p.get('original_price'),0.01)
 if orig is not None and orig<p['price']:orig=None
 discount=num(p.get('discount'),0,100)
 if orig is None or (discount is not None and abs(discount-(1-p['price']/orig)*100)>2):discount=None
 if discount is None and orig is not None:discount=round((1-p['price']/orig)*100,2)
 return {'manufacturer':p.get('manufacturer'),'model':p.get('model') or p.get('model_number') or (attrs.get('model') or {}).get('value'),'description':p.get('description'),'original_price':orig,'discount':discount,'rating':r,'review_count':int(reviews) if reviews is not None and reviews.is_integer() else None,'images':list(dict.fromkeys(x for x in (p.get('images') or []) if safeurl(x))) if isinstance(p.get('images'),list) else [],'seller':p.get('seller'),'availability':p.get('availability'),'warranty':p.get('warranty') or (attrs.get('warranty') or {}).get('value'),'variants':p.get('variants') if isinstance(p.get('variants'),list) else [],'last_updated':p.get('last_updated'),'price_kind':'historical_dataset','source_id':p.get('original_id'),'original_file':p.get('original_file')}

def _upsert(c,rows,meta):
 stamp=now(); datasets={}
 for m in meta:
  row=dataset_row(m,stamp);datasets[row[0]]=row
 for p in rows:
  ds=source_id(p['source'])
  if ds not in datasets:datasets[ds]=dataset_row({'dataset':ds,'license':p.get('license'),'snapshot':p.get('snapshot')},stamp)
 explicit_ids={m['dataset'] for m in meta}
 many(c,'INSERT INTO datasets VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET source_url=excluded.source_url,author=excluded.author,dataset_name=excluded.dataset_name,license=excluded.license,snapshot=excluded.snapshot,original_files=excluded.original_files,quality_status=excluded.quality_status,metadata_notes=excluded.metadata_notes',[r for k,r in datasets.items() if k in explicit_ids])
 many(c,'INSERT INTO datasets VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING',[r for k,r in datasets.items() if k not in explicit_ids])
 existing=[r[0] for r in q(c,'SELECT name FROM brands').fetchall()]
 # Only known explicit title brands, not arbitrary first words (e.g. "Men", "Pack").
 explicit=existing+TITLE_BRANDS+[str(p['brand']).strip() for p in rows if p.get('brand') and len(str(p['brand']).strip())>=3 and norm(p['brand']) not in {'and','the','for','from','with','new','all','one','not','unknown','generic','none','nan','null'}]
 brandmap=collections.defaultdict(list)
 for b in sorted(set(explicit),key=lambda s:-len(s)):
  brandmap[norm(b).split()[0]].append(b)
 deps={};cats={};subs={};brands={};defs={};catdefs=set()
 classes=[];values=[];sources=[];offers=[];reviews=[];images=[];variants=[];queue=[];fts=[]
 for p in rows:
  pid=p['id'];department,cat,sub,typ=classify(p)
  did=ident(department);cid=ident(cat);sid=cid+'--'+ident(sub)
  deps[did]=(did,department);cats[cid]=(cid,did,cat);subs[sid]=(sid,cid,sub)
  brand,evidence=known_brand(p,brandmap);bid=ident(norm(brand)) if brand else None
  if bid:brands[bid]=(bid,brand)
  attrs=extract(p,cat,typ);md=_metadata(p,attrs);flags=quality_flags({**p,'category':cat});md['data_quality_flags']=flags
  fingerprint=hashlib.sha256((norm(p['name'])+'|'+p['currency']).encode()).hexdigest()[:32]
  classes.append((pid,cid,sid,typ,norm(typ),bid,evidence,fingerprint,j(attrs),j(md)))
  for k,a in attrs.items():
   defs[k]=(k,k.replace('_',' ').title(),a['unit'],'number' if a['unit'] else 'text');catdefs.add((cid,k))
   values.append((pid,k,a['value'],norm(a['value']),a['number'],a['raw'],a['evidence']))
  ds=source_id(p['source'])
  files=json.loads(datasets[ds][6]);original_file=md['original_file'] or (files[0] if len(files)==1 else None)
  sources.append((pid,ds,md['source_id'],original_file,p['category']))
  offers.append((pid,p['price'],p['currency'],md['original_price'],md['discount'],md['seller'],safeurl(p.get('product_url')),md['availability'],p.get('snapshot'),'historical_dataset'))
  if md['rating'] is not None or md['review_count'] is not None:reviews.append((pid,md['rating'],md['review_count'],p.get('snapshot')))
  for url in md['images']:images.append((pid,url))
  for index,v in enumerate(md['variants']):
   if isinstance(v,dict):variants.append((pid+':'+str(index),pid,j(v)))
  if cat=='Other' or typ in ('Unclassified','Other Fashion') or flags:queue.append((pid,'; '.join((['Title/source category not specific enough'] if cat=='Other' or typ in ('Unclassified','Other Fashion') else [])+flags),'pending'))
  fts.append((pid,p['name']+' '+(brand or '')+' '+cat+' '+typ))
 for table,cols,rows_ in [('departments',2,deps.values()),('categories',3,cats.values()),('subcategories',3,subs.values()),('brands',2,brands.values()),('attribute_definitions',4,defs.values()),('category_attributes',2,catdefs)]:
  many(c,'INSERT INTO '+table+' VALUES ('+','.join('?' for _ in range(cols))+') ON CONFLICT DO NOTHING',list(rows_))
 # Refresh only imported IDs. Retain other datasets and all account/session data.
 ids=[(p['id'],) for p in rows]
 for table in ['product_attribute_values','product_images','product_variants','product_reviews','classification_review_queue']:
  many(c,'DELETE FROM '+table+' WHERE product_id=?',ids)
 many(c,'INSERT INTO product_classifications VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET category_id=excluded.category_id,subcategory_id=excluded.subcategory_id,product_type=excluded.product_type,product_type_key=excluded.product_type_key,brand_id=excluded.brand_id,brand_evidence=excluded.brand_evidence,fingerprint=excluded.fingerprint,attributes_json=excluded.attributes_json,metadata_json=excluded.metadata_json',classes)
 many(c,'INSERT INTO product_attribute_values VALUES (?,?,?,?,?,?,?)',values)
 many(c,'INSERT INTO product_sources VALUES (?,?,?,?,?) ON CONFLICT(product_id,dataset_id) DO UPDATE SET original_id=excluded.original_id,original_file=excluded.original_file,source_category=excluded.source_category',sources)
 many(c,'INSERT INTO product_offers VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET price=excluded.price,currency=excluded.currency,original_price=excluded.original_price,discount=excluded.discount,seller=excluded.seller,product_url=excluded.product_url,availability=excluded.availability,observed_at=excluded.observed_at,price_kind=excluded.price_kind',offers)
 for table,n,items in [('product_reviews',4,reviews),('product_images',2,images),('product_variants',3,variants),('classification_review_queue',3,queue)]:
  many(c,'INSERT INTO '+table+' VALUES ('+','.join('?' for _ in range(n))+')',items)
 if not os.getenv('DATABASE_URL'):
  # Do not retain obsolete entries for re-imported products.
  if ids:
   idset=[x[0] for x in ids]
   for i in range(0,len(idset),500):
    batch=idset[i:i+500];q(c,'DELETE FROM master_fts WHERE product_id IN ('+','.join('?' for _ in batch)+')',batch)
  many(c,'INSERT INTO master_fts VALUES (?,?)',fts)
 return len(classes)

def migrate(allow_postgres=False,force=False):
 if os.getenv('DATABASE_URL') and not allow_postgres:raise RuntimeError('Explicit owner migration consent required for PostgreSQL')
 if ready() and not force:return 0
 init()
 meta=json.loads((ROOT/'catalog'/'sources.json').read_text())
 # One transaction: partial migrations never become visible.
 with transaction() as c:
  create_schema(c)
  rows=[json.loads(r[0]) for r in q(c,'SELECT payload FROM products ORDER BY id').fetchall()]
  # All archive rows are normalized without changing legacy records.
  count=_upsert(c,rows,meta)
  for ds,n in collections.Counter(source_id(p['source']) for p in rows).items():
   q(c,'INSERT INTO import_logs VALUES (?,?,?,?,?,?,?)',(str(uuid.uuid4()),ds,now(),n,0,'success','Retained normalized archive (not original raw CSV).'))
  q(c,'INSERT INTO master_schema_version VALUES (?,?) ON CONFLICT(version) DO NOTHING',(VERSION,now()))
 clear_cache()
 return count

def import_records(records,meta):
 """Incremental import of already mapped, validated records, transactional and idempotent."""
 if not ready():raise RuntimeError('Run the owner migration first')
 if not records or len(records)>5000:raise ValueError('Provide between 1 and 5,000 rows per batch')
 ds=meta['dataset'];dataset_row(meta,now()); normalized=[];seen=set()
 for r in records:
  p=dict(r);name=str(p.get('name') or '').strip();price=num(p.get('price'),0.01);currency=str(p.get('currency') or '').upper()
  if not name or not price or not re.fullmatch('[A-Z]{3}',currency):raise ValueError('Every row needs a name, positive price and explicit ISO currency')
  if not isinstance(p.get('specs',{}),dict):raise ValueError('specs must be an object')
  # Preserve independently supplied source ID. Idempotent fallback uses title, price, currency.
  identity=str(p.get('original_id') or f'{norm(name)}|{price}|{currency}')
  pid=hashlib.sha256((ds+'|'+identity).encode()).hexdigest()[:24]
  if pid in seen:continue
  seen.add(pid);p.update(id=pid,name=name[:500],price=price,currency=currency,category=str(p.get('category') or 'Other')[:100],brand=str(p.get('brand') or '')[:100],specs={str(k)[:80]:str(v)[:500] for k,v in p.get('specs',{}).items() if v is not None},source='https://www.kaggle.com/datasets/'+ds,license=meta.get('license'),snapshot=meta.get('snapshot'),product_url=safeurl(p.get('product_url')) or '')
  normalized.append(p)
 with transaction() as c:
  many(c,'INSERT INTO products(id,name,category,brand,price,currency,payload,search_text) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,category=excluded.category,brand=excluded.brand,price=excluded.price,currency=excluded.currency,payload=excluded.payload,search_text=excluded.search_text',[(p['id'],p['name'],p['category'],p['brand'],p['price'],p['currency'],j(p),norm(p['name']+' '+p['brand']+' '+' '.join(p['specs'].values()))) for p in normalized])
  _upsert(c,normalized,[meta])
  q(c,'INSERT INTO import_logs VALUES (?,?,?,?,?,?,?)',(str(uuid.uuid4()),ds,now(),len(normalized),len(records)-len(normalized),'success','Validated mapped records.'))
 clear_cache()
 return {'dataset':ds,'imported':len(normalized),'duplicate_rows_in_batch':len(records)-len(normalized)}

# Query layer ----------------------------------------------------------------
BASE=' FROM products p JOIN product_classifications pc ON pc.product_id=p.id JOIN categories c ON c.id=pc.category_id JOIN subcategories sc ON sc.id=pc.subcategory_id JOIN departments d ON d.id=c.department_id LEFT JOIN brands b ON b.id=pc.brand_id'
SELECT='SELECT p.payload,pc.attributes_json,pc.metadata_json,d.name,c.name,sc.name,pc.product_type,b.name,pc.brand_evidence,pc.fingerprint'
def criteria(c):
 return dict(c or {})
def where(criteria,exclude_budget=False):
 f=criteria or {};cl=[];args=[]
 def add(s,*v):cl.append(s);args.extend(v)
 if f.get('category'):add('(c.id=? OR lower(c.name)=?)',ident(f['category']),norm(f['category']))
 if f.get('category'):
  cid=ident(f['category'])
  for term in {'footwear':('paint brush','daily planner'),'clothing':('sketchbook','router holder','router shelf'),'smartphones':('cable protector','mesh stickers','phone case','screen protector')}.get(cid,()):
   add('lower(p.name) NOT LIKE ?','%'+term+'%')
 if f.get('subcategory'):add('(sc.id=? OR lower(sc.name)=?)',str(f['subcategory']),norm(f['subcategory']))
 if f.get('product_type'):
  t=norm(f['product_type'])
  # A broad shoe/clothing request matches the category; a specific type is exact.
  if t not in ('shoes','footwear','clothing','fashion accessories','watches','headphones') or not f.get('category'):
   if t=='headphones' and f.get('category')=='Headphones':pass
   else:add('pc.product_type_key=?',t)
 if f.get('brand'):add('pc.brand_id=?',ident(norm(f['brand'])))
 for field,op in [('brands','IN'),('exclude_brands','NOT IN')]:
  if f.get(field):
   vals=[ident(norm(x)) for x in f[field]]
   clause='pc.brand_id '+op+' ('+','.join('?' for _ in vals)+')'
   add(clause,*vals)
 if f.get('currency'):add('p.currency=?',str(f['currency']).upper())
 if f.get('exclude_condition'):
  for term in ('refurbished','renewed','second hand','second-hand','pre-owned','pre owned','used -','(used)'):
   add('lower(p.name) NOT LIKE ?','%'+term+'%')
 if not exclude_budget:
  if f.get('min_price') is not None:add('p.price>=?',f['min_price'])
  if f.get('max_price') is not None:add('p.price<=?',f['max_price'])
 if f.get('min_rating') is not None:add('EXISTS (SELECT 1 FROM product_reviews r WHERE r.product_id=p.id AND r.rating>=?)',f['min_rating'])
 if f.get('q'):
  # Strict token candidate retrieval. Named models require the correct numeric phrase below.
  ts=tokens(str(f['q']))[:10]
  if ts and all(re.fullmatch(r'[a-z0-9]+',t) for t in ts):
   if os.getenv('DATABASE_URL'):
    add("to_tsvector('simple',p.search_text) @@ to_tsquery('simple',?)",' & '.join(t+':*' for t in ts))
   else:add("p.id IN (SELECT product_id FROM master_fts WHERE master_fts MATCH ?)",' AND '.join('"'+t+'"*' for t in ts))
  else:
   for t in ts:add('lower(p.name) LIKE ?', '%'+t+'%')
 for k,v in (f.get('attributes') or {}).items():
  if isinstance(v,dict):
   bounds=[(col,float(v[op])) for op,col in [('min','>='),('max','<=')] if v.get(op) is not None]
   if bounds:add('EXISTS (SELECT 1 FROM product_attribute_values av WHERE av.product_id=p.id AND av.attribute_id=?'+''.join(' AND av.numeric_value '+col+'?' for col,_ in bounds)+')',k,*(n for _,n in bounds))
  else:
   vs=v if isinstance(v,list) else [v]
   if vs:add('EXISTS (SELECT 1 FROM product_attribute_values av WHERE av.product_id=p.id AND av.attribute_id=? AND av.value_key IN ('+','.join('?' for _ in vs)+'))',k,*(norm(x) for x in vs))
 for k,vs in (f.get('exclude_attributes') or {}).items():
  if vs:
   add('EXISTS (SELECT 1 FROM product_attribute_values av WHERE av.product_id=p.id AND av.attribute_id=?)',k)
   add('NOT EXISTS (SELECT 1 FROM product_attribute_values av WHERE av.product_id=p.id AND av.attribute_id=? AND av.value_key IN ('+','.join('?' for _ in vs)+'))',k,*(norm(x) for x in vs))
 return (' WHERE '+' AND '.join(cl) if cl else ''),args
def record(row):
 p=json.loads(row[0]);attrs=json.loads(row[1]);meta=json.loads(row[2])
 p['original_specifications']=p.get('specs',{})
 p.update(meta,department=row[3],source_category=p['category'],category=row[4],subcategory=row[5],product_type=row[6],brand=row[7],brand_evidence=row[8],attributes=attrs,fingerprint=row[9],dataset=source_id(p['source']),source_url=p['source'])
 # Always expose original records separately; normalized fields drive the UI/comparison.
 p['specs']={k:a['value']+((' '+a['unit']) if a['unit'] else '') for k,a in attrs.items()}
 p['selling_price']=p['price'];p['images']=[];p['image']=None
 p['product_url']=safeurl(p.get('product_url'))
 p['price_note']='Historical dataset price; current price and stock are not verified.'
 from backend.identity import (implausible_price as _implausible,
  placeholder_price as _placeholder, identity_mismatch as _mismatch,
  accessory_evidence as _accessory, cpu_tier as _cpu_tier)
 p['implausible_price']=_implausible(p['category'],p['price'],p['currency'])
 p['placeholder_price']=_placeholder(p['price'],p['currency'])
 flags=list(p.get('data_quality_flags') or [])
 def _flag(note):
  if note not in flags:flags.append(note)
 if p['placeholder_price']:
  _flag('Placeholder-like recorded price (₹5 or less); flagged and demoted in default browse, not repriced')
 elif p['implausible_price']:
  _flag('Implausible device price for category; flagged and demoted, not repriced')
 mismatch=_mismatch(p['name'],p['category'],p.get('product_type'))
 if mismatch:
  p['identity_candidate']={'category':mismatch['candidate_category'],'type':mismatch['candidate_type'],'reason':mismatch['reason']}
  _flag(f"Stored category/type disagrees with primary item identity ({mismatch['candidate_category']}/{mismatch['candidate_type']}); quarantined from strict {p['category']} browse, not reclassified in the database")
 if _accessory(p['name']) and p.get('model'):
  # e.g. Ambrane power bank with model='iPhone 12': the model field names
  # the compatible device, not this product. Flag it; do not present it
  # as the product's own model.
  _flag('Model field may name a compatible device, not this accessory; verify compatibility before purchase')
  p['model_is_compatibility']=True
 if p['category']=='Laptops' and _cpu_tier(p)==0:
  p['obsolete_processor']=True
  _flag('Recorded processor is below modern minimum (Celeron/Pentium/Atom class); demoted in default browse')
 if flags:p['data_quality_flags']=flags
 # Condition: unknown is not new. Only a recorded condition may claim
 # 'new'; excluding refurbished listings never verifies condition.
 from backend.offers import normalize_condition as _norm_cond
 recorded_condition=_norm_cond(p.get('condition'))
 if not recorded_condition and re.search(r'\b(?:refurbished|renewed|reconditioned)\b',p['name'],re.I):recorded_condition='refurbished'
 elif not recorded_condition and re.search(r'\b(?:pre-?owned|second[ -]hand)\b',p['name'],re.I):recorded_condition='used'
 elif not recorded_condition and re.search(r'\bopen[ -]box\b',p['name'],re.I):recorded_condition='open_box'
 p['condition']=recorded_condition or 'unknown'
 p['condition_label']=({'new':'New (recorded)','refurbished':'Refurbished (recorded)','used':'Used (recorded)','open_box':'Open box (recorded)'}[recorded_condition] if recorded_condition else 'Condition unknown — not verified new')
 # Readable display title/spec chips/model code for cards, chat,
 # compare, details and catalog; raw_title preserves the stored
 # listing title and name is never rewritten (search/identity).
 from backend.product_title import annotate_product as _annotate_title
 return _annotate_title(p)
# Light candidate rows: everything ranking/dedupe/facets need without
# parsing payload+metadata JSON or classifying identity per row. Full
# records are hydrated only for the displayed page/shortlist.
_LIGHT_JOINS=' LEFT JOIN product_reviews r ON r.product_id=p.id LEFT JOIN product_offers o ON o.product_id=p.id'
def _light_sql(with_attrs):
 if with_attrs:attrs='pc.attributes_json'
 elif os.getenv('DATABASE_URL'):
  attrs=','.join("(pc.attributes_json::jsonb->'%s'->>'value')"%k for k in ('ram_gb','storage_gb','size','capacity_l'))
 else:
  attrs=','.join("json_extract(pc.attributes_json,'$.%s.value')"%k for k in ('ram_gb','storage_gb','size','capacity_l'))
 return ('SELECT p.id,p.name,p.price,p.currency,c.name,pc.product_type,b.name,pc.fingerprint,'
  'r.rating,r.review_count,o.discount,o.original_price,'+attrs+BASE+_LIGHT_JOINS)
def _light_row(row,with_attrs):
 pid,name,price,currency,cat,typ,brand,fingerprint,rating,reviews,discount,orig=row[:12]
 out={'id':pid,'name':name,'price':price,'currency':currency,'category':cat,
  'product_type':typ,'brand':brand,'fingerprint':fingerprint,'rating':rating,
  'review_count':reviews,'discount':discount,'original_price':orig,'labels':[]}
 if with_attrs:
  try:attrs=json.loads(row[12]) if isinstance(row[12],str) else (row[12] or {})
  except ValueError:attrs={}
  out['attributes']=attrs
  # No specs dict on light rows: it duplicated every attribute value
  # as a new string (~1KB/row retained in a 17k pool) and light-row
  # consumers read attributes; displayed rows are hydrated full
  # records with real specs. Downgraded/light rows already had {}.
  out['specs']={}
 else:
  # Minimal attributes: only the dedupe spec-signature keys.
  out['attributes']={k:{'value':v} for k,v in zip(('ram_gb','storage_gb','size','capacity_l'),row[12:16]) if v not in (None,'')}
  out['specs']={}
 return out
def _fetch_light(f,ids=None,with_attrs=False,extra=None,extra_args=()):
 w,args=where(f)
 if ids is not None:
  if not ids:return []
  w+=(' AND ' if w else ' WHERE ')+'p.id IN ('+','.join('?' for _ in ids)+')';args+=list(ids)
 if extra:
  w+=(' AND ' if w else ' WHERE ')+extra;args+=list(extra_args)
 with transaction(readonly=True) as c:
  rows=q(c,_light_sql(with_attrs)+w+' ORDER BY p.price,p.id',args).fetchall()
 return [_light_row(r,with_attrs) for r in rows]
_KIND_LIKE={'case':('case','cover','bumper','holster','pouch'),
 'screen_protector':('screen','protector','guard','tempered','glass'),
 'lens_protector':('lens','protector','guard','camera'),
 'charger':('charger','charging','power bank','powerbank','adapter'),
 'cable':('cable','cord'),'strap':('strap','band'),
 'holder':('holder','stand','mount','bracket'),
 'sleeve':('sleeve','bag','backpack')}
def _annotate_identity(rows):
 # Precompute identity flags once per pool row (primary identity,
 # stored-category quarantine, accessory evidence/kind, variant key);
 # facet/count/recommend/refinement passes over the pool then reuse
 # the immutable tuple instead of reclassifying per pass. Shallow row
 # copies (derived pools, cache copy-out) share the tuple. Internal
 # only: displayed rows are hydrated full records without this key.
 from backend.identity import row_identity_flags,spec_signature
 for r in rows:
  if '_identity' not in r:
   r['_identity']=row_identity_flags(r['name'],r['category'],r.get('product_type'))
   # Variant-dedupe spec signature for this row shape, reused by
   # every dedupe/count pass. Invariant under with-attrs -> light
   # downgrade (the four signature keys are exactly the ones the
   # downgrade preserves, with the same recorded values).
   r['_spec_sig']=spec_signature(r)
   # No retained _attr_items tuple: it cost ~0.6KB/row (~10MB per 17k
   # pool) to save _pool_facets re-walking the attributes dict; the
   # facet pass now builds those items transiently per row instead.
 return rows
def _accessory_fallback_light(f,with_attrs=False):
 """Compatible accessories across stored categories, SQL-prefiltered.

 Previously this scanned every catalog row in Python (45k on live) and
 chat repeated it ~5x per turn. The LIKE prefilter is a superset of
 accessory_match (device tokens + kind words must appear in the title);
 accessory_match still makes the exact decision per candidate."""
 from backend.identity import parse_accessory_query,accessory_match,accessory_subtype_rank_for_row
 parsed=parse_accessory_query(f.get('q') or '')
 if not parsed:return []
 scope={k:v for k,v in f.items() if k not in ('category','subcategory','product_type','q','attributes','exclude_attributes','sort','priorities')}
 kind_words=_KIND_LIKE.get(parsed['kind'],())
 clauses=[];args=[]
 if kind_words:
  clauses.append('('+' OR '.join('lower(p.name) LIKE ?' for _ in kind_words)+')')
  args+=['%'+w+'%' for w in kind_words]
 device_tokens=tokens(parsed['device'])
 if len(device_tokens)>1:
  for t in device_tokens:
   clauses.append('lower(p.name) LIKE ?');args.append('%'+t+'%')
 rows=_annotate_identity(_fetch_light(scope,with_attrs=with_attrs,
  extra=' AND '.join(clauses) if clauses else None,extra_args=args))
 matched=[]
 for row in rows:
  if not accessory_match(row['name'],parsed['kind'],parsed['device']):continue
  # Exact accessory sub-type first (real cases above lens/screen
  # protectors), then stored accessory categories before polluted
  # device-category rows, then price.
  tier=0 if 'accessor' in (row['category'] or '').casefold() or 'accessor' in (row['product_type'] or '').casefold() else 1
  matched.append((accessory_subtype_rank_for_row(row,parsed['kind']),tier,row['price'],row['id'],row))
 matched.sort(key=lambda m:m[:4])
 return [m[4] for m in matched]
def _accessory_fallback(f,include_evidence=True):
 """Explicit accessory query: compatible accessories stored under other
 categories (cases as Smartphones/Fashion Accessories/Other). Budget/
 brand/condition filters still apply; the device itself and charger
 cases never match a phone-case query. Returns [] honestly."""
 light=_accessory_fallback_light(f)
 if not light:return []
 by_id={}
 for i in range(0,len(light),500):
  for p in all_matches({},[r['id'] for r in light[i:i+500]],include_evidence=False):by_id[p['id']]=p
 out=[by_id[r['id']] for r in light if r['id'] in by_id]
 if f.get('exclude_condition'):
  out=[p for p in out if p.get('condition') not in ('refurbished','used','open_box')]
 from backend.evidence import attach_images
 return attach_images(out) if include_evidence else out
def _light_matches_uncached(f,with_attrs=False):
 rows=_fetch_light(f,with_attrs=with_attrs)
 if f.get('q'):
  ts=tokens(f['q']);rows=[p for p in rows if ts and match_score(ts,p) is not None]
  if not rows and ts and all(not any(ch.isdigit() for ch in t) for t in ts) and any(len(t)>=5 for t in ts):
   # Spelling fallback: light scan, exact matcher decides.
   relaxed={k:v for k,v in f.items() if k!='q'}
   matched=[p for p in _fetch_light(relaxed) if match_score(ts,p) is not None]
   if with_attrs and matched:
    by_id={p['id']:p for p in _fetch_light(relaxed,[p['id'] for p in matched],with_attrs=True)}
    rows=[by_id[p['id']] for p in matched if p['id'] in by_id]
   else:rows=matched
   rows.sort(key=lambda p:(p['price'],p['id']))
  from backend.identity import parse_accessory_query,filter_exact_accessory
  parsed=parse_accessory_query(f.get('q') or '')
  if parsed:
   seen={p['id'] for p in rows}
   rows=rows+[p for p in _accessory_fallback_light(f,with_attrs=with_attrs) if p['id'] not in seen]
   # Exact sub-type only while exact rows exist in the (budget/brand
   # filtered) pool: a case query never surfaces a tempered-glass
   # protector alongside real cases in search, chat, count or facets.
   # With no exact row the near accessories stay, honestly labelled
   # downstream, instead of an empty result.
   rows=filter_exact_accessory(_annotate_identity(rows),parsed['kind'])
 return _annotate_identity(rows)
def _canonical_scope(f):
 # Cache-key canonicalization: semantically identical criteria must
 # share one pool/rank computation (cold distinct laptop chat was
 # 11.38s live; a repeat with 60000.0 vs 60000, reordered
 # exclude_brands or different q casing must not pay it again).
 # Only proven-equivalent normalizations: q tokens/parse are
 # case-insensitive, currency is upper-cased in SQL, brand lists are
 # SQL IN sets matched by normalized id, integral floats equal ints,
 # empty/None filters are no-ops in where(), nested dict order is
 # irrelevant. Category/product_type casing is kept (identity guards
 # compare it exactly).
 out={}
 for k,v in (f or {}).items():
  if v in (None,'',[],{}):continue
  if k=='q':v=' '.join(str(v).casefold().split())
  elif k=='currency':v=str(v).upper()
  elif k in ('brands','exclude_brands'):
   v=sorted({str(x).strip().casefold() for x in v if str(x).strip()})
   if not v:continue
  elif isinstance(v,dict):
   v={dk:(int(dv) if isinstance(dv,float) and dv.is_integer() else dv)
      for dk,dv in sorted(v.items()) if dv not in (None,'',[],{})}
   if not v:continue
  elif isinstance(v,float) and v.is_integer():v=int(v)
  elif isinstance(v,str):v=v.strip()
  out[k]=v
 return dict(sorted(out.items()))
_pool_cache={};_pool_lock=threading.Lock();_pool_stripes=_stripes()
# Filters that can be applied exactly in Python on a cached superset
# pool (same semantics as where(): brand matched by normalized brand
# id, brandless rows dropped by brand IN/NOT IN, inclusive price
# bounds, pool order price/id preserved by filtering). A distinct
# cold chat ("exclude Dell under 45000" after "exclude HP under
# 60000", or after startup prewarm of the base Laptops pool) then
# reuses the base pool instead of re-scanning/re-parsing 17k rows.
# Derived scopes are themselves cached in a separate bounded LRU
# (default <=2 entries / <=12k rows, env-tunable): one chat derives
# the same brand/budget scope for slider facets, count, recommend
# and refinement facets, and previously re-filtered+re-copied
# thousands of rows on every one of those passes. The derived cache
# is separate from the base pool cache, so derived scopes can never
# evict the base pool; total pool memory stays bounded by
# <=2 base pools/<=20k rows plus the derived LRU bound. A derived
# entry expires no later than the base pool it was derived from, so
# it never extends the stale window beyond the pool TTL.
_SIMPLE_POOL_FILTERS=('brand','brands','exclude_brands','min_price','max_price','product_type')
_derived_cache=collections.OrderedDict();_derived_lock=threading.Lock();_derived_stripes=_stripes()
def _derived_limits():
 # Default <=4 entries/<=12k rows: derived row dicts are cheap
 # copies, but they pin the base pool's nested attributes/flags
 # alive after base eviction, so the row bound counts against the
 # same 512MB budget. Entry count was raised 2->4 (2026-12-31):
 # rows, not entries, bound memory, and 2 entries meant a small
 # scope evicted a large derived pool. 0 disables (P1 mitigation).
 return (_env_int('SHOPSMART_DERIVED_POOL_MAX_ENTRIES',4,0,32),
  _env_int('SHOPSMART_DERIVED_POOL_MAX_ROWS',12000,0,120000))
def _pool_limits():
 # Base-pool bound: <=6 entries and <=20k rows TOTAL across entries
 # (row cap unchanged from the P1 hotfix: two annotated pools
 # totalling 32,744 rows crash-looped the free instance). Entry
 # count was raised 2->6 on 2026-12-31 after live evidence that
 # small searches evicted the 17,031-row prewarmed Laptops pool
 # under the 2-entry cap (pool collapsed to 2 entries/96 rows, next
 # laptop chat paid 26.8s). Rows bound memory; entries only bound
 # bookkeeping. One largest-category pool (17,031) plus small
 # scopes fits; a second large pool still evicts instead of
 # coexisting. A single scope larger than the row cap is served
 # uncached. 0 entries/rows disables pool caching entirely.
 return (_env_int('SHOPSMART_POOL_MAX_ENTRIES',6,0,16),
  _env_int('SHOPSMART_POOL_MAX_ROWS',20000,0,120000))
def _pool_key(scope,with_attrs):
 return (_db_key(),with_attrs,j(scope))
def _cached_pool_entry(scope,with_attrs):
 key=_pool_key(scope,with_attrs)
 with _pool_lock:
  hit=_pool_cache.get(key)
  if hit and time.monotonic()-hit[0]<_pool_ttl():
   return hit
 return None
def _cached_pool(scope,with_attrs):
 hit=_cached_pool_entry(scope,with_attrs)
 return hit[1] if hit else None
def _product_type_filter(scope):
 # Replicates where(): broad type labels matching the category add
 # no SQL filter; a specific type is exact on product_type_key.
 if not scope.get('product_type'):return None
 t=norm(scope['product_type'])
 if t not in ('shoes','footwear','clothing','fashion accessories','watches','headphones') or not scope.get('category'):
  if t=='headphones' and scope.get('category')=='Headphones':return None
  return t
 return None
def _filter_pool_rows(rows,scope):
 type_key=_product_type_filter(scope)
 brand_ids=None
 if scope.get('brand'):brand_ids={ident(norm(scope['brand']))}
 elif scope.get('brands'):brand_ids={ident(norm(x)) for x in scope['brands']}
 exclude_ids={ident(norm(x)) for x in scope['exclude_brands']} if scope.get('exclude_brands') else None
 lo=scope.get('min_price');hi=scope.get('max_price')
 out=[];_bid_cache={};_type_cache={}
 for r in rows:
  if type_key is not None:
   pt=r.get('product_type') or ''
   if _type_cache.get(pt) is None:_type_cache[pt]=norm(pt)
   if _type_cache[pt]!=type_key:continue
  if brand_ids is not None or exclude_ids is not None:
   if not r.get('brand'):continue  # SQL IN/NOT IN drops NULL brand
   bid=_bid_cache.get(r['brand'])
   if bid is None:bid=_bid_cache[r['brand']]=ident(norm(r['brand']))
   if brand_ids is not None and bid not in brand_ids:continue
   if exclude_ids is not None and bid in exclude_ids:continue
  if lo is not None and not (r['price'] is not None and r['price']>=lo):continue
  if hi is not None and not (r['price'] is not None and r['price']<=hi):continue
  out.append(dict(r))
 return out
def _downgrade_pool_rows(rows):
 # with_attrs=True pool serving a light request: same row shape as
 # _light_row(with_attrs=False) (minimal dedupe attributes, no specs).
 out=[]
 for r in rows:
  row=dict(r);attrs=r.get('attributes') or {}
  row['attributes']={k:{'value':attrs[k]['value']} for k in ('ram_gb','storage_gb','size','capacity_l')
   if isinstance(attrs.get(k),dict) and attrs[k].get('value') not in (None,'')}
  row['specs']={};out.append(row)
 return out
def _superset_pool(scope,with_attrs):
 """Rows for scope derived from a cached base pool, or None.

 Only for non-q scopes: a q pool already had exact-accessory
 filtering applied on the unfiltered set, so budget-filtering it
 afterwards could hide near accessories the SQL path would show.
 Derived results are LRU-cached (bounded entries/rows); callers
 always receive row copies, so scoring/dedupe mutation of a
 returned row cannot pollute the cached derived pool."""
 base={k:v for k,v in scope.items() if k not in _SIMPLE_POOL_FILTERS}
 if scope.get('q') and base!=scope:return None
 if base==scope and with_attrs:return None
 key=_pool_key(scope,with_attrs)
 max_entries,max_rows=_derived_limits()
 def hit_rows():
  if not max_entries or not max_rows:return None
  with _derived_lock:
   hit=_derived_cache.get(key)
   if hit and time.monotonic()<hit[0]:
    _derived_cache.move_to_end(key)
    return [dict(r) for r in hit[1]]
   if hit:_derived_cache.pop(key,None)
  return None
 cached=hit_rows()
 if cached is not None:return cached
 # Coalesce concurrent derivations of the same scope.
 stripe=_derived_stripes[int(hashlib.sha256(repr(key).encode()).hexdigest()[:8],16)%len(_derived_stripes)]
 with stripe:
  cached=hit_rows()
  if cached is not None:return cached
  # Prefer the with_attrs pool (serves both shapes); fall back to a
  # same-shape base pool.
  for source_attrs in (True,False):
   if with_attrs and not source_attrs:continue
   entry=_cached_pool_entry(base,source_attrs)
   if entry is None:continue
   base_ts,rows=entry
   derived=_filter_pool_rows(rows,scope) if base!=scope else [dict(r) for r in rows]
   if source_attrs and not with_attrs:derived=_downgrade_pool_rows(derived)
   # A derived scope as large as its base pool (exact-shape hit,
   # with-attrs downgrade, product_type==category facet scope) is
   # not cached: copying it would double that pool's memory for a
   # scope whose facet/browse result is already cached per scope.
   if max_entries and max_rows and len(derived)<=max_rows and len(derived)<len(rows):
    expiry=min(time.monotonic()+_pool_ttl(),base_ts+_pool_ttl())
    with _derived_lock:
     total=sum(len(v[1]) for v in _derived_cache.values())
     while _derived_cache and (len(_derived_cache)>=max_entries or total+len(derived)>max_rows):
      _old,evicted=_derived_cache.popitem(last=False);total-=len(evicted[1])
     _derived_cache[key]=(expiry,[dict(r) for r in derived])
   return derived
  return None
def light_matches(f,with_attrs=False):
 """Shared light candidate pool for search/browse/count/facets/chat.

 One computation serves the concurrent search+filters+price-range
 calls a page makes; identical concurrent requests coalesce. Bounded
 (<=2 base pools / <=20k rows total by default, plus the bounded
 derived-pool LRU; _pool_limits) so it cannot OOM a small instance.
 Rows are copies; nested attributes are shared read-only."""
 start=time.monotonic()
 scope=_canonical_scope({k:v for k,v in f.items() if k not in ('priorities','sort')})
 derived=_superset_pool(scope,with_attrs)
 if derived is not None:
  _log_slow('light_pool_derived',start,len(derived));return derived
 key=_pool_key(scope,with_attrs)
 max_entries,max_rows=_pool_limits()
 def compute():
  rows=_light_matches_uncached(scope,with_attrs=with_attrs)
  if max_entries and len(rows)<=max_rows:
   with _pool_lock:
    total=sum(len(v[1]) for v in _pool_cache.values())
    # Evict smallest pools first: a small new scope must not evict
    # the large prewarmed category pool when dropping another small
    # scope frees enough room (live 2026-12-31 pool thrash).
    while _pool_cache and (len(_pool_cache)>=max_entries or total+len(rows)>max_rows):
     old=min(_pool_cache,key=lambda k:len(_pool_cache[k][1]))
     total-=len(_pool_cache.pop(old)[1])
  _log_slow('light_pool',start,len(rows))
  return rows
 return _cached(_pool_cache,_pool_lock,_pool_stripes,key,
  _pool_ttl(),compute,max(1,max_entries),
  copy_fn=lambda rows:[dict(r) for r in rows],
  cache_if=lambda rows:bool(max_entries) and len(rows)<=max_rows)
_SCORE_KEYS=('score','score_breakdown','scoring_weights','adjusted_rating','rating_confidence','reason','labels','implausible_price','accessory_in_device_category','use_case_gate','priority_evidence','review_credibility_evidence')
def _hydrate(light_rows):
 """Full records for a displayed page/shortlist, in light-row order,
 with variant + scoring fields computed on the pool merged in."""
 if not light_rows:return []
 by_id={p['id']:p for p in all_matches({},[r['id'] for r in light_rows])}
 out=[]
 for r in light_rows:
  full=by_id.get(r['id'])
  if full is None:continue
  for k in ('variant_options','variant_count','variant_colours')+_SCORE_KEYS:
   if r.get(k) not in (None,[],{}):full[k]=r[k]
  full.setdefault('labels',r.get('labels') or [])
  out.append(full)
 return out
def all_matches(f,ids=None,include_evidence=True):
 w,args=where(f)
 if ids is not None:
  if not ids:return []
  w+=(' AND ' if w else ' WHERE ')+'p.id IN ('+','.join('?' for _ in ids)+')';args+=list(ids)
 with transaction(readonly=True) as c:
  rows=q(c,SELECT+BASE+w+' ORDER BY p.price,p.id',args).fetchall()
 out=[record(r) for r in rows]
 if f.get('q'):
  ts=tokens(f['q']);out=[p for p in out if ts and match_score(ts,p) is not None]
  if not out and ts and all(not any(ch.isdigit() for ch in t) for t in ts) and any(len(t)>=5 for t in ts):
   relaxed={k:v for k,v in f.items() if k!='q'}
   condition,params=where(relaxed)
   if ids is not None:
    if not ids:return []
    condition+=(' AND ' if condition else ' WHERE ')+'p.id IN ('+','.join('?' for _ in ids)+')';params+=list(ids)
   matched=[]
   with transaction(readonly=True) as c:
    cursor=q(c,'SELECT p.id,p.name,b.name'+BASE+condition,params)
    while batch:=cursor.fetchmany(512):
     for pid,name,brand in batch:
      if match_score(ts,{'name':name,'brand':brand or ''}) is not None:matched.append(pid)
   # Fetch only matching rows, not the entire catalog payload, for spelling fallback.
   out=[]
   for i in range(0,len(matched),500):out.extend(all_matches(relaxed,matched[i:i+500],include_evidence=False))
   out.sort(key=lambda p:(p['price'],p['id']))
  if ids is None:
   # Explicit accessory query: augment strict-category results with
   # compatible accessories stored under other categories. Never
   # substitutes the device itself (accessory_match enforces that).
   from backend.identity import parse_accessory_query
   if parse_accessory_query(f.get('q') or ''):
    seen={p['id'] for p in out}
    out=out+[p for p in _accessory_fallback(f,include_evidence=False) if p['id'] not in seen]
 from backend.evidence import attach_images
 return attach_images(out) if include_evidence else out
_ACCESSORY_NAME_LIKE=('%mouse pad%','%mousepad%','%sticker%','%decal%','%charger case%','%charging case%','%case for%','%cover for%','%compatible for%','%compatible with%','%watch strap%','%arm bag%','%armband%','%screen protector%','%tempered glass%','%charging cable%','%laptop sleeve%','%laptop bag%','%cooling pad%')
_browse_cache={};_browse_lock=threading.Lock();_browse_stripes=_stripes()
def _strict_browse_rows(f,sort):
 # Coalesced TTL cache: identity scan of a 17k-row category is the
 # expensive part; catalog data changes only on import/migration
 # (which clear caches), so the long TTL is safe. Shallow list copy:
 # row dicts are treated read-only by callers (page hydration copies
 # fields out).
 cachekey=(_db_key(),sort,j(_canonical_scope({k:v for k,v in f.items() if k not in ('priorities','sort')})))
 start=time.monotonic()
 def compute():
  rows=_strict_browse_rows_uncached(f,sort);_log_slow('strict_browse',start,len(rows));return rows
 # <=6 entries by default (was 24): each entry is a deduped category
 # list (up to ~15k light dicts live), so 24 scopes could pin far
 # more than the pool bound. Oversize lists are served uncached.
 return _cached(_browse_cache,_browse_lock,_browse_stripes,cachekey,
  _cache_ttl(),compute,
  _env_int('SHOPSMART_BROWSE_MAX_ENTRIES',6,1,64),copy_fn=list,
  cache_if=lambda rows:len(rows)<=20000)
def _strict_browse_rows_uncached(f,sort):
 """Category-browse pool (light columns): stored-category pollution is
 quarantined query-time, colour variants collapse to one slot, and the
 returned total is the strict deduped count actually browsable.
 Default (recommended) sort demotes placeholder/implausible prices and
 obsolete-processor laptops below plausible identity-true rows, then
 budget-band fit / cheapest-first. Explicit price_asc keeps price order
 after the same identity quarantine + dedupe. No DB write is made."""
 from backend.identity import (browse_exclusion,dedupe_variants,
  implausible_price,placeholder_price,cpu_tier)
 # Exact derivation from a cached superset pool when available: the
 # pool holds the same rows the SQL below would return for the base
 # scope (price/id order, fingerprint included); simple brand/price
 # filters, fingerprint dedup, identity quarantine and variant
 # dedupe then run in the same order as the SQL path. Attributes are
 # stripped so variant dedupe sees the same (empty) spec signature
 # as SQL browse rows. Cold distinct chat scopes (facets count for
 # max_price/exclude variants) no longer re-scan 17k rows in SQL +
 # identity classification per scope.
 scope=_canonical_scope({k:v for k,v in f.items() if k not in ('priorities','sort')})
 derived=_superset_pool(scope,False) if f.get('category') else None
 if derived is not None:
  rows=[(r['id'],r['name'],r['price'],r['currency'],r['category'],
   r['product_type'],r['brand'],r['fingerprint'],r.get('_identity'))
   for r in derived]
 else:
  w,args=where(f)
  with transaction(readonly=True) as c:
   rows=q(c,'SELECT p.id,p.name,p.price,p.currency,c.name,pc.product_type,b.name,pc.fingerprint'+BASE+w+' ORDER BY p.price,p.id',args).fetchall()
 return _strict_browse_tail(rows,f,sort)
def _strict_browse_tail(rows,f,sort):
 # rows: (id,name,price,currency,category,product_type,brand,
 # fingerprint[,identity flags]) in price/id order. Fingerprint
 # dedup, identity quarantine, variant dedupe, then sort.
 # sort=None returns the deduped count only (int), via the
 # count-only dedupe that skips variant-option bookkeeping.
 # Spec signature stays empty here exactly as before (attributes
 # stripped), even when identity flags are carried through.
 from backend.identity import (browse_exclusion,dedupe_variants,
  dedupe_variant_count,implausible_price,placeholder_price,cpu_tier)
 requested=f.get('category')
 light=[];seen_fingerprint=set()
 for row in rows:
  pid,name,price,currency,cat,typ,brand,fingerprint=row[:8]
  flags=row[8] if len(row)>8 else None
  if fingerprint in seen_fingerprint:continue
  seen_fingerprint.add(fingerprint)
  if requested:
   excluded=flags[3] if flags and requested==cat else browse_exclusion(name,requested,typ)
   if excluded:continue
  if sort is None:
   # Count-only: dedupe_variant_count needs category/brand/price,
   # the flags (or name without them) and the empty spec signature.
   entry={'category':cat,'brand':brand,'price':price,'_spec_sig':()}
   if flags:entry['_identity']=flags
   else:entry['name']=name
  else:
   entry={'id':pid,'name':name,'price':price,'currency':currency,'category':cat,'product_type':typ,'brand':brand,'_spec_sig':()}
   if flags:entry['_identity']=flags
  light.append(entry)
 if sort is None:
  return dedupe_variant_count(light)
 light=dedupe_variants(light)
 if sort=='price_asc':
  light.sort(key=lambda p:(p['price'],p['id']))
 else:
  def key(p):
   demoted=1 if (placeholder_price(p['price'],p['currency']) or implausible_price(p['category'],p['price'],p['currency'])) else 0
   obsolete=1 if p['category']=='Laptops' and cpu_tier(p)==0 else 0
   if f.get('max_price') is not None:
    lo=f.get('min_price') or 0;target=lo+0.75*(float(f['max_price'])-lo)
    band=abs(p['price']-target)
   else:band=p['price']
   return (demoted,obsolete,band,p['price'],p['id'])
  light.sort(key=key)
 return light
_sorted_cache={};_sorted_lock=threading.Lock();_sorted_stripes=_stripes()
def paginated(f,page=1,limit=24):
 sort=f.get('sort','recommended');start=time.monotonic()
 if f.get('q') or sort not in ('recommended','price_asc'):
  # Cache the sorted+deduped light pool: repeat/concurrent searches
  # then only hydrate their page instead of re-sorting 17k rows.
  _scope=_canonical_scope({k:v for k,v in f.items() if k!='priorities'});_scope.setdefault('sort','recommended')
  cachekey=(_db_key(),j(_scope))
  # <=2 entries by default (was 3): each is a scored copy of a whole
  # search pool (~15k dicts live). Oversize pools served uncached.
  rows=_cached(_sorted_cache,_sorted_lock,_sorted_stripes,cachekey,
   _pool_ttl(),
   lambda:_paginated_pool(f,sort),
   _env_int('SHOPSMART_SORTED_MAX_ENTRIES',2,1,16),copy_fn=list,
   cache_if=lambda rows:len(rows)<=20000)
  _log_slow('paginated',start,len(rows))
  return _hydrate([_explain_scored(r) for r in rows[(page-1)*limit:page*limit]]),len(rows)
 light=_strict_browse_rows(f,sort)
 total=len(light);_log_slow('paginated_browse',start,total)
 return _hydrate(light[(page-1)*limit:page*limit]),total
def _paginated_pool(f,sort):
  from backend.v3 import sort_products
  from backend.product_search import relevance_key
  from backend.identity import browse_exclusion_for_row,dedupe_variants
  # Light pool shared with facets/count; full records only for the page.
  rows=light_matches(f,with_attrs=sort!='recommended')
  if f.get('q'):
   rows=list(dedup(rows))
   if sort=='recommended':
    # Relevance/identity before price: q=laptop must not lead with a
    # mouse pad, q=iPhone 13 not with charger cases, and an accessory
    # query ranks its exact sub-type (cases) above protectors.
    rows.sort(key=lambda p:relevance_key(tokens(f['q']),p,f['q']))
    rows=dedupe_variants(rows)
   else:
    rows=dedupe_variants(list(dedup(sort_products(scoring(rows,f,explain=False),sort))))
  else:
   if f.get('category'):
    rows=[p for p in rows if not browse_exclusion_for_row(p,f['category'])]
   rows=dedupe_variants(list(dedup(sort_products(scoring(rows,f,explain=False),sort))))
  return rows
def get_product(pid):
 rows=all_matches({},[pid]);return rows[0] if rows else None
def catalog_categories():
 # TTL-cached: chat target resolution calls this several times per
 # turn; uncached it was a full GROUP BY round-trip each time (a
 # large share of the ~1.5s live warm-repeat chat). Catalog changes
 # only on import/migration, which clear caches. Copies out.
 def compute():
  with transaction(readonly=True) as c:
   rows=q(c,'SELECT c.id,c.name,d.name,COUNT(pc.product_id) FROM categories c JOIN departments d ON d.id=c.department_id JOIN product_classifications pc ON pc.category_id=c.id GROUP BY c.id,c.name,d.name ORDER BY c.name').fetchall()
  return [{'id':r[0],'name':r[1],'department':r[2],'count':r[3]} for r in rows]
 return _cached(_categories_cache,_categories_lock,_categories_stripes,
  _db_key(),_cache_ttl(),compute,4,
  copy_fn=lambda rows:[dict(r) for r in rows])
def subcategories(category):
 def compute():
  with transaction(readonly=True) as c:
   rows=q(c,'SELECT sc.id,sc.name,pc.product_type,COUNT(*) FROM subcategories sc JOIN categories c ON c.id=sc.category_id JOIN product_classifications pc ON pc.subcategory_id=sc.id WHERE c.id=? OR lower(c.name)=? GROUP BY sc.id,sc.name,pc.product_type ORDER BY sc.name',(ident(category),norm(category))).fetchall()
  return [{'id':r[0],'name':r[1],'product_type':r[2],'count':r[3]} for r in rows]
 return _cached(_subcategories_cache,_subcategories_lock,
  _subcategories_stripes,(_db_key(),ident(category),norm(category)),
  _cache_ttl(),compute,64,copy_fn=lambda rows:[dict(r) for r in rows])
def has_product_type(category,product_type,currency='INR'):
 """True when the category pool contains the product_type.

 Chat product-type validation previously computed full category
 facets (aggregation + strict-count tail over thousands of rows)
 just to check type existence -- one of the ~4 uncached passes in a
 cold chat. This scans the shared base pool (building it once, as
 the facet call did, so later facet/recommend scopes still derive
 from it) with early exit. Existence semantics match the facet
 product_types list, without its top-200 truncation."""
 if not category or not product_type:return False
 target=norm(product_type);seen={}
 scope=_canonical_scope({'category':category,'currency':currency})
 entry=_cached_pool_entry(scope,True)
 # Read-only scan of the canonical cached rows when present (no
 # 17k-row copy-out per chat turn); build via light_matches otherwise.
 rows=entry[1] if entry else light_matches(scope,with_attrs=True)
 for r in rows:
  typ=r.get('product_type') or ''
  hit=seen.get(typ)
  if hit is None:hit=seen[typ]=(norm(typ)==target)
  if hit:return True
 return False
def dedup(ps):
 seen=set()
 for p in ps:
  if p['fingerprint'] not in seen:seen.add(p['fingerprint']);yield p
_facet_cache={};_facet_lock=threading.Lock()
_rank_cache={};_rank_lock=threading.Lock();_rank_stripes=[threading.Lock() for _ in range(16)]
def clear_cache():
 """Invalidate every catalog cache and bump the cache generation.

 Called by every in-process catalog write: migrate(),
 import_records(), evidence import, review ingest/refresh, legacy
 catalog ingest (via the catalog invalidator registry) and retailer
 offer ingest. The generation bump also orphans any entry an
 in-flight computation inserts after this clear, so pre-import rows
 cannot be served after an import completes."""
 with _generation_lock:_cache_generation[0]+=1
 with _facet_lock:_facet_cache.clear()
 with _rank_lock:_rank_cache.clear()
 with _browse_lock:_browse_cache.clear()
 with _pool_lock:_pool_cache.clear()
 with _derived_lock:_derived_cache.clear()
 with _sorted_lock:_sorted_cache.clear()
 with _count_lock:_count_cache.clear()
 with _categories_lock:_categories_cache.clear()
 with _subcategories_lock:_subcategories_cache.clear()
 _ready_cache.clear();clear_stats_cache();_dataset_stats_cache.clear()
register_cache_invalidator(clear_cache)
def cache_stats():
 return {'pool_entries':len(_pool_cache),
  'pool_rows':sum(len(v[1]) for v in _pool_cache.values()),
  'derived_pool_entries':len(_derived_cache),
  'derived_pool_rows':sum(len(v[1]) for v in _derived_cache.values()),
  'browse_entries':len(_browse_cache),'facet_entries':len(_facet_cache),
  'sorted_entries':len(_sorted_cache),
  'rank_entries':len(_rank_cache),
  'cache_generation':_cache_generation[0]}
_warm_started=[False]
def _rss_mb():
 """Current RSS in MB (Linux /proc), or None when unavailable."""
 try:
  for line in Path('/proc/self/status').read_text().splitlines():
   if line.startswith('VmRSS:'):return int(line.split()[1])/1024
 except (OSError,ValueError,IndexError):pass
 return None
def _warm_cache_now(cats=None):
 """Sequential, time- and memory-budgeted startup prewarm (background).

 Cold distinct laptop search was 7.84s and HP-exclusion chat 13.7s
 on the Render free instance (PR #9 staging) while warm was fast:
 the first request paid pool fetch + facets aggregations + strict
 browse identity scan. But the PR #12 prewarm (largest-category
 facets + facets-type + browse + q=laptop pool + search page +
 recommend + two more category browses) retained two annotated
 pools totalling 32,744 rows plus browse/sorted entries and
 crash-looped the free 512MB instance within a minute (staging P1,
 2026-12-30; mitigated live with SHOPSMART_WARM_CACHE=0).

 Default prewarm is therefore bounded by the pool row cap:
  1. largest category facets (populates the shared with-attrs base
     pool + strict-browse count that chat/search/recommend reuse;
     distinct budget/brand scopes derive from it in Python),
  2. largest category facets with product_type == category (the
     exact scope chat validation/slider use; derives from the same
     pool, only the small facet result is retained),
  3. largest category strict browse (derives from that pool),
  4. facets for the largest other category whose pool fits in the
     remaining row-cap budget alongside the first (live: Smartphones
     1,408 next to Laptops 17,031 = 18,439 <= 20,000), so the second
     most common chat category is not cold either. A category that
     would evict the first pool is never prewarmed by default.
 SHOPSMART_WARM_FULL=1 restores the extra steps (facets-type,
 q=laptop pool/search, recommend, next-two browses) for a larger
 instance; the pool row cap still bounds retained rows there.
 Each step is heavy-gated through the normal cache paths, failures
 are logged per step and never block serving, and steps stop when
 SHOPSMART_WARM_BUDGET_S (default 45s) is exhausted or current RSS
 exceeds SHOPSMART_WARM_MAX_RSS_MB (default 340; 0 disables the
 guard). With the 1800s pool TTL the prewarm survives well past
 the first minutes after deploy. Returns completed step labels."""
 try:budget=max(5.0,float(os.getenv('SHOPSMART_WARM_BUDGET_S','45')))
 except (TypeError,ValueError):budget=45.0
 max_rss=_env_int('SHOPSMART_WARM_MAX_RSS_MB',340,0,65536)
 full=os.getenv('SHOPSMART_WARM_FULL')=='1'
 deadline=time.monotonic()+budget
 if cats is None:cats=catalog_categories()
 cats=sorted(cats,key=lambda c:-c['count'])
 done=[]
 def step(label,fn):
  if time.monotonic()>=deadline:
   _perf.info('cache_warm step=%s skipped=budget',label);return False
  rss=_rss_mb()
  if max_rss and rss is not None and rss>max_rss:
   _perf.info('cache_warm step=%s skipped=memory rss_mb=%.0f max_rss_mb=%s',
    label,rss,max_rss);return False
  start=time.monotonic()
  try:
   fn();done.append(label)
   _perf.info('cache_warm step=%s ms=%.0f cache=%s',label,
    (time.monotonic()-start)*1000,cache_stats())
   return True
  except Exception:
   _perf.exception('cache_warm step=%s failed',label);return False
 big=[c for c in cats if c['count']>=1000]
 if big:
  top=big[0]
  step('facets:'+top['name'],
   lambda:facets({'category':top['name'],'currency':'INR'}))
  # Chat criteria commonly carry product_type == category; that
  # facet scope is distinct in the cache even though it derives
  # from the same pool.
  step('facets-type:'+top['name'],
   lambda:facets({'category':top['name'],'product_type':top['name'],
    'currency':'INR'}))
  step('browse:'+top['name'],
   lambda:_strict_browse_rows({'category':top['name'],'currency':'INR'},'recommended'))
  _max_entries,_max_rows=_pool_limits()
  if _max_entries>=2 and _max_rows:
   second=next((c for c in big[1:]
    if top['count']+c['count']<=_max_rows),None)
   if second:
    step('facets:'+second['name'],
     lambda second=second:facets(
      {'category':second['name'],'currency':'INR'}))
 if full:
  laptops=next((c for c in big if c['name']=='Laptops'),None)
  if laptops:
   step('pool:q=laptop',
    lambda:light_matches({'q':'laptop','currency':'INR'},with_attrs=True))
   step('search:q=laptop',
    lambda:paginated({'q':'laptop','currency':'INR'},1,24))
   step('recommend:Laptops',
    lambda:recommend({'category':'Laptops','currency':'INR'}))
  for cat in big[1:3]:
   step('browse:'+cat['name'],
    lambda cat=cat:_strict_browse_rows({'category':cat['name'],'currency':'INR'},'recommended'))
 return done
def warm_cache_async():
 """Start _warm_cache_now in a background thread after deploy, so
 the first user search/chat does not pay the cold scans. Only for a
 real (Postgres) catalog unless SHOPSMART_WARM_CACHE=1;
 SHOPSMART_WARM_CACHE=0 disables even on Postgres."""
 if _warm_started[0]:return False
 if os.getenv('SHOPSMART_WARM_CACHE')=='0':return False
 if not os.getenv('DATABASE_URL') and os.getenv('SHOPSMART_WARM_CACHE')!='1':return False
 _warm_started[0]=True
 def run():
  time.sleep(2)
  try:_warm_cache_now()
  except Exception:_perf.exception('cache_warm failed')
 threading.Thread(target=run,name='shopsmart-cache-warm',daemon=True).start()
 return True
def _sql_facets(f):
 w,args=where(f)
 # One pooled connection for every aggregation (was one fresh Neon
 # connection per GROUP BY query).
 con=connect()
 try:
  def group(sql,join='',tail=''):
   return q(con,sql+BASE+join+w+tail,args).fetchall()
  count=group('SELECT COUNT(DISTINCT pc.fingerprint)')[0][0]
  from backend.identity import normalize_brand as _nb
  brands=[{'value':v,'count':n} for v,n in group('SELECT b.name,COUNT(DISTINCT pc.fingerprint)',tail=' GROUP BY b.name ORDER BY COUNT(DISTINCT pc.fingerprint) DESC,b.name LIMIT 201') if v and _nb(v)]
  types=[{'value':v,'count':n} for v,n in group('SELECT pc.product_type,COUNT(DISTINCT pc.fingerprint)',tail=' GROUP BY pc.product_type ORDER BY COUNT(DISTINCT pc.fingerprint) DESC,pc.product_type LIMIT 200')]
  attrs=collections.defaultdict(list)
  for k,v,n,mn,mx in group('SELECT av.attribute_id,av.value,COUNT(DISTINCT pc.fingerprint),MIN(av.numeric_value),MAX(av.numeric_value)',join=' JOIN product_attribute_values av ON av.product_id=p.id',tail=' GROUP BY av.attribute_id,av.value ORDER BY av.attribute_id,COUNT(DISTINCT pc.fingerprint) DESC,av.value'):
   attrs[k].append((v,n,mn,mx))
  fields=[]
  for k,rows in attrs.items():
   numerics=[(mn,mx) for _,_,mn,mx in rows if mn is not None and mx is not None]
   fields.append({'id':k,'name':k.replace('_',' ').title(),'unit':unit_for(k),'values':[{'value':v,'count':n} for v,n,_,_ in rows[:200]],'distinct_values':len(rows),'coverage':sum(n for _,n,_,_ in rows),'range':{'min':min(mn for mn,_ in numerics),'max':max(mx for _,mx in numerics)} if numerics else None})
  ratings=group('SELECT MIN(r.rating),MAX(r.rating)',join=' LEFT JOIN product_reviews r ON r.product_id=p.id')[0]
  prices={cur:{'min':mn,'max':mx} for cur,mn,mx in group('SELECT p.currency,MIN(p.price),MAX(p.price)',tail=' GROUP BY p.currency')}
 finally:
  _release(con,True)
 stored_count=count
 if f.get('category'):
  try:count=len(_strict_browse_rows(f,'recommended'))
  except Exception:pass
 return {'count':count,'stored_count':stored_count,'brands':brands[:200],'product_types':types,'attributes':fields,'price_ranges':prices,'rating_range':{'min':ratings[0],'max':ratings[1]} if ratings[0] is not None else None}
_facet_stripes=_stripes()
def facets(f,ignore_budget=False):
 base=dict(f)
 if ignore_budget:
  base.pop('min_price',None);base.pop('max_price',None)
 cachekey=(_db_key(),os.getenv('SHOPSMART_LOCAL_RESEARCH_EVIDENCE',''),j(_canonical_scope({k:v for k,v in base.items() if k not in ('priorities','sort')})))
 start=time.monotonic()
 def compute():
  result=_facets_uncached(base);_log_slow('facets',start,result.get('count'));return result
 return _cached(_facet_cache,_facet_lock,_facet_stripes,cachekey,
  _cache_ttl(),compute,_env_int('SHOPSMART_FACET_MAX_ENTRIES',32,1,256))
def _pool_facets(base):
 """Category facets aggregated from the shared light pool.

 Replicates _sql_facets semantics exactly (distinct-fingerprint
 counts per brand/type/attribute value, numeric ranges, rating and
 price ranges, stored_count vs strict browsable count) while
 populating/reusing the pool that search/chat/recommend share, so
 one cold chat no longer pays 6 GROUP BY scans + a strict-browse
 identity scan for each of its ~4 facet scopes. Distinct scopes
 (max_price, exclude_brands) derive from the cached base pool."""
 rows=light_matches(base,with_attrs=True)
 from backend.identity import normalize_brand as _nb
 stored=len({r['fingerprint'] for r in rows})
 brand_fps={};type_fps={};attr_fps={};attr_nums={}
 rating_min=rating_max=None;currencies={}
 # Single aggregation pass over the (derived-cached) rows; locals and
 # get-or-create instead of setdefault chains, rating range tracked
 # in place instead of materializing every rating.
 for r in rows:
  fp=r['fingerprint'];brand=r['brand']
  if brand:
   fps=brand_fps.get(brand)
   if fps is None:brand_fps[brand]={fp}
   else:fps.add(fp)
  typ=r['product_type'];fps=type_fps.get(typ)
  if fps is None:type_fps[typ]={fp}
  else:fps.add(fp)
  _items=r.get('_attr_items')
  if _items is None:
   _items=tuple((k,a['value'],a.get('number'))
    for k,a in (r.get('attributes') or {}).items()
    if isinstance(a,dict) and a.get('value') is not None)
  for k,value,number in _items:
   by_value=attr_fps.get(k)
   if by_value is None:by_value=attr_fps[k]={}
   fps=by_value.get(value)
   if fps is None:by_value[value]={fp}
   else:fps.add(fp)
   if number is not None:
    rng=attr_nums.get(k)
    if rng is None:attr_nums[k]=[number,number]
    else:
     if number<rng[0]:rng[0]=number
     if number>rng[1]:rng[1]=number
  rating=r['rating']
  if rating is not None:
   if rating_min is None or rating<rating_min:rating_min=rating
   if rating_max is None or rating>rating_max:rating_max=rating
  currency=r['currency'];price=r['price'];rng=currencies.get(currency)
  if rng is None:currencies[currency]=[price,price]
  else:
   if price<rng[0]:rng[0]=price
   if price>rng[1]:rng[1]=price
 # SQL: ORDER BY count DESC,name LIMIT 201, then normalize-filter,
 # then [:200]. Replicate the order of operations.
 brands=[{'value':v,'count':len(fps)} for v,fps in
  sorted(brand_fps.items(),key=lambda kv:(-len(kv[1]),kv[0]))[:201]]
 brands=[b for b in brands if _nb(b['value'])][:200]
 types=[{'value':v,'count':len(fps)} for v,fps in
  sorted(type_fps.items(),key=lambda kv:(-len(kv[1]),kv[0] or ''))[:200]]
 fields=[]
 for k in sorted(attr_fps):
  values=[{'value':v,'count':len(fps)} for v,fps in
   sorted(attr_fps[k].items(),key=lambda kv:(-len(kv[1]),str(kv[0])))]
  fields.append({'id':k,'name':k.replace('_',' ').title(),
   'unit':unit_for(k),'values':values[:200],
   'distinct_values':len(values),
   'coverage':sum(v['count'] for v in values),
   'range':({'min':attr_nums[k][0],'max':attr_nums[k][1]}
    if k in attr_nums else None)})
 try:
  count=_strict_browse_tail(
   [(r['id'],r['name'],r['price'],r['currency'],r['category'],
     r['product_type'],r['brand'],r['fingerprint'],r.get('_identity'))
    for r in rows],base,None)
 except Exception:count=stored
 return {'count':count,'stored_count':stored,'brands':brands,
  'product_types':types,'attributes':fields,
  'price_ranges':{k:{'min':v[0],'max':v[1]} for k,v in currencies.items()},
  'rating_range':({'min':rating_min,'max':rating_max}
   if rating_min is not None else None)}
def _facets_uncached(base):
 if base.get('category') and not base.get('q'):return _pool_facets(base)
 if not base.get('q'):return _sql_facets(base)
 # SQL filters applied before aggregation over the shared light pool.
 # Exact model match uses the same matcher as recommendations.
 from backend.identity import dedupe_variants as _dv
 ps=_dv(list(dedup(light_matches(base,with_attrs=True)))); brands=collections.Counter(); types=collections.Counter();attrs=collections.defaultdict(collections.Counter);ratings=[];nums=collections.defaultdict(list);currencies={}
 for p in ps:
  if p['brand']:brands[p['brand']]+=1
  types[p['product_type']]+=1
  for k,a in p['attributes'].items():
   attrs[k][a['value']]+=1
   if a.get('number') is not None:nums[k].append(a['number'])
  if p['rating'] is not None:ratings.append(p['rating'])
  rng=currencies.setdefault(p['currency'],[p['price'],p['price']]);rng[0]=min(rng[0],p['price']);rng[1]=max(rng[1],p['price'])
 def options(counter,limit=200):return [{'value':v,'count':n} for v,n in sorted(counter.items(),key=lambda x:(-x[1],norm(x[0])))[:limit]]
 from backend.identity import normalize_brand as _nb2
 return {'count':len(ps),'brands':[b for b in options(brands) if _nb2(b['value'])],'product_types':options(types),'attributes':[{'id':k,'name':k.replace('_',' ').title(),'unit':unit_for(k),'values':options(ctr),'distinct_values':len(ctr),'coverage':sum(ctr.values()),'range':{'min':min(nums[k]),'max':max(nums[k])} if nums[k] else None} for k,ctr in sorted(attrs.items())], 'price_ranges':{k:{'min':v[0],'max':v[1]} for k,v in currencies.items()},'rating_range':{'min':min(ratings),'max':max(ratings)} if ratings else None}
def price_ranges(f):
 if f.get('q'):return facets(f)['price_ranges']
 w,args=where(f)
 with transaction(readonly=True) as c:rows=q(c,'SELECT p.currency,MIN(p.price),MAX(p.price)'+BASE+w+' GROUP BY p.currency',args).fetchall()
 return {currency:{'min':mn,'max':mx} for currency,mn,mx in rows}
_count_cache={};_count_lock=threading.Lock();_count_stripes=_stripes()
def count_matches(f):
 # Count independent product identities, not alternative same-name offers.
 # Category counts are the strict browsable count (quarantined stored
 # pollution and colour-variant duplicates excluded), matching
 # paginated() totals; /api/categories remains the stored count.
 # Coalesced TTL cache: price-range/slider calls repeat this per page.
 key=(_db_key(),j(_canonical_scope({k:v for k,v in f.items() if k not in ('priorities','sort')})))
 def compute():
  from backend.identity import dedupe_variant_count
  if f.get('q'):return dedupe_variant_count(list(dedup(light_matches(f))))
  if f.get('category'):return len(_strict_browse_rows(f,'recommended'))
  w,args=where(f)
  with transaction(readonly=True) as c:return q(c,'SELECT COUNT(DISTINCT pc.fingerprint)'+BASE+w,args).fetchone()[0]
 return _cached(_count_cache,_count_lock,_count_stripes,key,
  _count_ttl(),compute,64)

_dataset_stats_cache={}
def dataset_statistics():
 # TTL-cached (about-modal endpoint; was ~6 queries x N datasets +
 # evidence counts on every call). Catalog-static like categories.
 _key=_db_key();_hit=_dataset_stats_cache.get(_key)
 if _hit and time.monotonic()-_hit[0]<_cache_ttl():
  return copy.deepcopy(_hit[1])
 result=_dataset_statistics_uncached()
 _dataset_stats_cache[_key]=(time.monotonic(),result)
 return copy.deepcopy(result)
def _dataset_statistics_uncached():
 with transaction(readonly=True) as c:
  ds=q(c,'SELECT id,source_url,author,dataset_name,license,snapshot,original_files,imported_at,quality_status,metadata_notes FROM datasets ORDER BY id').fetchall()
  result=[]
  for row in ds:
   ident_=row[0]
   products=q(c,'SELECT COUNT(*),COUNT(DISTINCT pc.brand_id) FROM product_sources ps JOIN product_classifications pc ON ps.product_id=pc.product_id WHERE ps.dataset_id=?',(ident_,)).fetchone()
   cats=q(c,'SELECT c.name,COUNT(*) FROM product_sources ps JOIN product_classifications pc ON pc.product_id=ps.product_id JOIN categories c ON c.id=pc.category_id WHERE ps.dataset_id=? GROUP BY c.name ORDER BY c.name',(ident_,)).fetchall()
   sub=q(c,'SELECT c.name,sc.name,pc.product_type,COUNT(*) FROM product_sources ps JOIN product_classifications pc ON pc.product_id=ps.product_id JOIN categories c ON c.id=pc.category_id JOIN subcategories sc ON sc.id=pc.subcategory_id WHERE ps.dataset_id=? GROUP BY c.name,sc.name,pc.product_type ORDER BY c.name,sc.name',(ident_,)).fetchall()
   attrs=q(c,'SELECT av.attribute_id,COUNT(*) FROM product_sources ps JOIN product_attribute_values av ON av.product_id=ps.product_id WHERE ps.dataset_id=? GROUP BY av.attribute_id ORDER BY av.attribute_id',(ident_,)).fetchall()
   bs=q(c,'SELECT DISTINCT b.name FROM product_sources ps JOIN product_classifications pc ON ps.product_id=pc.product_id JOIN brands b ON b.id=pc.brand_id WHERE ps.dataset_id=? ORDER BY b.name',(ident_,)).fetchall()
   if not products[0]:continue
   cov=q(c,'SELECT COUNT(r.rating),COUNT(r.review_count),COUNT(o.original_price),COUNT(o.product_url),COUNT(pc.brand_id) FROM product_sources ps JOIN product_classifications pc ON pc.product_id=ps.product_id LEFT JOIN product_reviews r ON r.product_id=ps.product_id LEFT JOIN product_offers o ON o.product_id=ps.product_id WHERE ps.dataset_id=?',(ident_,)).fetchone()
   result.append(dict(dataset=ident_,source_url=row[1],author=row[2],dataset_name=row[3],license=row[4],snapshot=row[5],original_files=json.loads(row[6]),imported_at=row[7],quality_status=row[8],metadata_notes=row[9],total_products=products[0],unique_brands=products[1],brands=[r[0] for r in bs],categories=dict(cats),subcategories=[{'category':a,'subcategory':b,'product_type':t,'count':n} for a,b,t,n in sub],attributes=dict(attrs),coverage=dict(zip(['ratings','review_counts','original_prices','product_links','brand_labels'],cov)),original_raw_row_count=None))
  counts=q(c,'SELECT COUNT(*),COUNT(DISTINCT brand_id),COUNT(DISTINCT fingerprint),COUNT(DISTINCT category_id),COUNT(DISTINCT subcategory_id),COUNT(DISTINCT product_type_key) FROM product_classifications').fetchone()
  data=q(c,'SELECT COUNT(*) FROM classification_review_queue').fetchone()[0]
  av=q(c,'SELECT c.name,av.attribute_id,COUNT(*) FROM product_attribute_values av JOIN product_classifications pc ON pc.product_id=av.product_id JOIN categories c ON c.id=pc.category_id GROUP BY c.name,av.attribute_id ORDER BY c.name,av.attribute_id').fetchall()
  coverage={k:q(c,sql).fetchone()[0] for k,sql in [('ratings','SELECT COUNT(*) FROM product_reviews WHERE rating IS NOT NULL'),('review_counts','SELECT COUNT(*) FROM product_reviews WHERE review_count IS NOT NULL'),('images','SELECT COUNT(DISTINCT product_id) FROM product_images'),('variants','SELECT COUNT(DISTINCT product_id) FROM product_variants'),('links','SELECT COUNT(*) FROM product_offers WHERE product_url IS NOT NULL'),('original_prices','SELECT COUNT(*) FROM product_offers WHERE original_price IS NOT NULL')]}
 from backend.evidence import counts as evidence_counts
 return {'evidence_counts':evidence_counts(),'datasets':result,'total_products':counts[0],'unique_brands':counts[1],'unique_title_currency_identities':counts[2],'category_count':counts[3],'subcategory_count':counts[4],'product_type_count':counts[5],'classification_review_count':data,'attribute_distribution':[{'category':a,'attribute':b,'count':n} for a,b,n in av],'coverage':coverage,'categories':catalog_categories()}

# Configurable, evidence-based feature preferences per use case; no benchmarks inferred.
USE_CASE_FEATURES={
 'gaming':{'ram_gb':.35,'refresh_rate_hz':.30,'storage_gb':.15,'battery_mah':.20},
 'photography':{'storage_gb':.40,'battery_mah':.25,'rear_camera_mp':.20,'front_camera_mp':.15},
 'coding':{'ram_gb':.45,'storage_gb':.40,'screen_inches':.15},
 'college':{'battery_life_h':.35,'ram_gb':.30,'storage_gb':.20,'weight_kg':-.15},
 'office':{'battery_life_h':.30,'ram_gb':.30,'storage_gb':.20,'weight_kg':-.20},
 'travel':{'battery_life_h':.40,'battery_mah':.25,'weight_kg':-.35},
 'battery':{'battery_life_h':.50,'battery_mah':.50},
 'camera':{'rear_camera_mp':.55,'front_camera_mp':.20,'storage_gb':.25},
 'display':{'screen_inches':.35,'refresh_rate_hz':.40,'battery_mah':.25},
 'performance':{'ram_gb':.45,'storage_gb':.30,'refresh_rate_hz':.25},
}
def feature_profile(ps,priorities):
 p=next((norm(x) for x in priorities if norm(x) in USE_CASE_FEATURES),None)
 if not p:return None,{}
 profile=dict(USE_CASE_FEATURES[p]);ranges={}
 for k in profile:
  values=[v for product in ps if (v:=product.get('attributes',{}).get(k,{}).get('number')) is not None]
  if values:ranges[k]=(min(values),max(values))
 return p,{k:(w,*ranges[k]) for k,w in profile.items() if k in ranges}
_PRIORITY_ATTR={'camera':('rear_camera_mp','rear camera','MP'),'photography':('rear_camera_mp','rear camera','MP'),'battery':('battery_mah','battery','mAh'),'display':('screen_inches','display','inch'),'performance':('ram_gb','RAM','GB'),'ram':('ram_gb','RAM','GB'),'storage':('storage_gb','storage','GB'),'charging':('charging_w','charging','W')}
def _explain_scored(p):
 """Build reason/priority_evidence for one scored row (deferred).

 scoring(explain=False) skips per-row explanation string/dict
 building for the thousands of pool rows that are never displayed;
 callers explain only the shortlist/page before hydration. Score,
 breakdown, gate and flags are computed for every row either way,
 so ordering is identical."""
 ctx=p.pop('_explain_ctx',None)
 if ctx is None:return p
 f,profile,priority_norms=ctx
 rating=p['rating'];n=p['review_count'];features=p['attributes']
 p['reason']=('Within the selected budget and matches the recorded filters. ' if f.get('min_price') is not None or f.get('max_price') is not None else 'Matches the recorded filters. ')+('Recorded rating '+str(rating)+'/5; '+('review count unavailable.' if n is None else str(n)+' reviews.') if rating is not None else 'Rating not available.')+(' '+str(len(features))+' documented attributes.' if features else '')
 if p.get('review_credibility_evidence',{}).get('rating_weight_multiplier',1)<1:p['reason']+=' Review-pattern evidence reduced the weight of the recorded rating.'
 if profile:p['reason']+=' Use-case weighting uses documented specifications only, not verified performance benchmarks.'
 if p.get('use_case_gate'):
  g=p['use_case_gate']
  p['reason']+=(' Meets the recorded '+g['use_case']+' minimum specifications.' if g['status']=='pass' else ' '+g['use_case'].title()+' minimum not established: '+'; '.join(g['missing'])+'.')
 if p.get('implausible_price'):p['reason']+=' Recorded price is implausible for this category and needs review; it is flagged, not repriced.'
 if p.get('accessory_in_device_category'):p['reason']+=' Title reads as an accessory, not the device itself.'
 # Stated-priority evidence, recorded values only (camera/battery/
 # display/performance captured from EN/Hinglish chat turns).
 evidence={}
 for pr in priority_norms:
  spec=_PRIORITY_ATTR.get(pr)
  if not spec or spec[0] in evidence:continue
  value=features.get(spec[0],{}).get('number')
  evidence[spec[0]]={'priority':pr,'label':spec[1],'value':value,'unit':spec[2],'status':'recorded' if value is not None else 'unknown'}
  p['reason']+=f" {spec[1].title()} priority: "+(f"recorded {value:g} {spec[2]}." if value is not None else 'specification unknown (not recorded).')
 if evidence:p['priority_evidence']=evidence
 return p
def scoring(ps,f,priorities=(),review_evidence=None,explain=True):
 if not ps:return []
 # Rating confidence shrinks toward a neutral documented mean. Missing review counts
 # have minimal confidence, while missing ratings receive no positive evidence.
 ratings=[p['rating'] for p in ps if p['rating'] is not None]
 mean=sum(ratings)/len(ratings) if ratings else 3.5
 prices=sorted(p['price'] for p in ps);lo,hi=prices[0],prices[-1]
 pref=f.get('attributes') or {}
 weights={'match':.35,'rating':.25,'value':.25,'features':.15}
 if any('cheap' in i or 'budget' in i or 'value' in i for i in priorities):weights={'match':.35,'rating':.15,'value':.40,'features':.10}
 if any('rating' in i for i in priorities):weights={'match':.35,'rating':.40,'value':.15,'features':.10}
 profile,feature_ranges=feature_profile(ps,priorities)
 if profile and feature_ranges:weights={'match':.35,'rating':.15,'value':.20,'features':.30}
 from backend.identity import budget_band_score,implausible_price,accessory_evidence,use_case_gate,DEVICE_CATEGORIES
 priority_norms=[norm(x) for x in priorities]
 cheap_priority=any('cheap' in i for i in priorities)
 # Value proxy: cost within eligible pool; don't compare mixed currencies.
 for p in ps:
  n=p['review_count'];rating=p['rating'];confidence=n/(n+50) if n is not None else .02
  adjusted=(confidence*rating+(1-confidence)*mean) if rating is not None else None
  rating_score=(adjusted/5)*(.5+.5*confidence) if adjusted is not None else 0
  review=(review_evidence or {}).get(p['id'])
  if review and rating is not None:
   from backend.review_rank import rating_multiplier
   multiplier=rating_multiplier(review);rating_score*=multiplier
   p['review_credibility_evidence']={**review,'rating_weight_multiplier':round(multiplier,4),'note':'Potentially suspicious patterns reduce rating confidence, not proof of review fraud.'}
  if f.get('max_price') is not None and not cheap_priority:
   # Rank within the stated budget band, not cheapest-first: a ₹12k 4GB
   # Celeron must not beat capable machines for "coding under ₹60,000".
   affordability=budget_band_score(p['price'],f['max_price'])
  elif hi>lo and lo>0:
   affordability=1-math.log(max(p['price'],lo)/lo)/math.log(hi/lo) if hi>lo else 1
  else:affordability=1
  features=p['attributes'];coverage=min(len(features)/8,1)
  # Explicit required attributes passed SQL mandatory filters; softer priority
  # signals only from recorded relevant data, not inferred use cases.
  hit=[]
  if priority_norms:
   feature_values=[norm(a['value']) for a in features.values()]
   hit=[pr for pr in priority_norms if pr and any(pr in v for v in feature_values)]
  feature_score=(.6*coverage+.4*len(hit)/len(priorities)) if priorities else coverage
  if feature_ranges:
   evidence_score=0
   for key,(w,minimum,maximum) in feature_ranges.items():
    value=features.get(key,{}).get('number')
    if value is None:continue
    relative=(value-minimum)/(maximum-minimum) if maximum>minimum else .5
    evidence_score+=abs(w)*(relative if w>0 else 1-relative)
   feature_score=.3*coverage+.7*evidence_score/sum(abs(x[0]) for x in feature_ranges.values())
  match=1 if pref or f.get('brand') or f.get('brands') or f.get('q') or f.get('product_type') else .9
  value=.65*affordability+.35*rating_score
  parts={'match':match,'rating':rating_score,'value':value,'features':feature_score}
  p['score']=round(100*sum(weights[k]*v for k,v in parts.items()),2)
  gate=use_case_gate(p,priorities)
  if gate:
   p['use_case_gate']=gate
   # Recorded below-minimum evidence ranks below unknown, which ranks
   # below a documented pass. Nothing is excluded or relabelled.
   p['score']=round(p['score']+{'pass':6,'unknown':-4,'below':-18}[gate['status']],2)
  p['implausible_price']=implausible_price(p['category'],p['price'],p['currency'])
  if p['implausible_price']:p['score']=round(p['score']-25,2)
  _flags=p.get('_identity')
  if p['category'] in DEVICE_CATEGORIES and (_flags[5] if _flags else accessory_evidence(p['name'],None,p.get('product_type'))):
   p['accessory_in_device_category']=True;p['score']=round(p['score']-25,2)
  p['score_breakdown']={k:round(v*100,1) for k,v in parts.items()}
  p['scoring_weights']=weights;p['adjusted_rating']=round(adjusted,3) if adjusted is not None else None
  p['rating_confidence']='review-count based' if n is not None else 'review count unavailable'
  p['_explain_ctx']=(f,profile,priority_norms)
  if explain:_explain_scored(p)
  p['labels']=[]
 # A documented use-case pass outranks unknown evidence, which outranks a
 # recorded below-minimum record, regardless of rating/price score.
 tier={'pass':0,'unknown':1,'below':2}
 ps.sort(key=lambda p:(tier.get((p.get('use_case_gate') or {}).get('status'),0),-p['score'],p['price'],p['id']))
 return ps
def _rank_uncached(f,priorities=(),exclude=(),limit=5):
 # Score the shared light pool; hydrate only the shortlist. Scoring
 # math/pool statistics are unchanged (attributes/rating/review/price
 # all come from the same stored tables as full records).
 all_=light_matches(f,with_attrs=True)
 if f.get('category'):
  # Chat/recommend shortlists use the same strict identity guard as
  # category browse: stored pollution never takes a shortlist slot.
  # Accessory-fallback rows whose identity is the requested accessory
  # category are kept (browse_exclusion checks requested, not stored).
  from backend.identity import browse_exclusion_for_row
  all_=[p for p in all_ if not browse_exclusion_for_row(p,f['category'])]
 if len({p['currency'] for p in all_})>1:raise ValueError('Choose one currency before ranking.')
 from backend.v3 import sort_products
 from backend.review_rank import ranking_evidence
 from backend.identity import dedupe_variants,parse_accessory_query,accessory_subtype_rank_for_row,filter_exact_accessory,accessory_mismatch_label
 scored=scoring(all_,f,priorities,ranking_evidence(f),explain=False)
 parsed=parse_accessory_query(f.get('q') or '')
 if parsed:
  # Exact sub-type strictly above other sub-types, and other
  # sub-types are dropped entirely while exact rows exist (the pool
  # already filters; this also covers rows the category guard may
  # have thinned). Score order kept within the exact tier.
  scored=filter_exact_accessory(scored,parsed['kind'])
  if f.get('sort','recommended')=='recommended':
   scored=sorted(scored,key=lambda p:accessory_subtype_rank_for_row(p,parsed['kind']))
 ranked=dedupe_variants(list(dedup(sort_products(scored,f.get('sort','recommended')))));remaining=[p for p in ranked if p['id'] not in set(exclude)]
 top=_hydrate([_explain_scored(r) for r in remaining[:limit]]);count=len(ranked)
 if top:
  for p in top:
   p.setdefault('labels',[])
   if parsed:
    # Reachable only when no exact sub-type is recorded: say so on
    # the card instead of presenting a protector as a case.
    label=accessory_mismatch_label(p['name'],parsed['kind'])
    if label and label not in p['labels']:p['labels'].append(label)
  top[0]['labels'].append('Highest documented match' if not exclude and f.get('sort','recommended')=='recommended' else 'First in selected ordering')
  min(top,key=lambda p:p['price'])['labels'].append('Lowest recorded price in this shortlist')
  rated=[p for p in top if p['rating'] is not None]
  if rated:max(rated,key=lambda p:(p['rating'],p['review_count'] or 0))['labels'].append('Highest recorded rating in this shortlist')
  # Value is explicitly a proxy and label is conditional on actual rating evidence.
  if any(p['review_count'] is not None and p['review_count']>0 for p in rated):max(rated,key=lambda p:p['score_breakdown']['value'])['labels'].append('Best documented value proxy in this shortlist')
  if f.get('attributes') or f.get('brand'):top[0]['labels'].append('Matches required filters')
 return top,count

def recommend(f,priorities=(),exclude=(),limit=5):
 # Canonical key: f['priorities'] is not read by _rank_uncached (the
 # priorities argument is), exclude order is a set, priority order is
 # preserved (first use-case profile wins) but duplicates collapse,
 # and an omitted sort equals 'recommended'.
 scope=_canonical_scope({k:v for k,v in (f or {}).items() if k!='priorities'})
 scope.setdefault('sort','recommended')
 prios=list(dict.fromkeys(str(p) for p in (priorities or ()) if p))
 key=hashlib.sha256(j([_db_key(),os.getenv('SHOPSMART_LOCAL_RESEARCH_EVIDENCE',''),scope,prios,sorted({str(x) for x in (exclude or ())}),limit]).encode()).hexdigest()
 start=time.monotonic()
 def compute():
  result=_rank_uncached(f,prios,exclude,limit);_log_slow('recommend',start,result[1]);return result
 return _cached(_rank_cache,_rank_lock,_rank_stripes,key,
  _rank_ttl(),compute,64,copy_fn=copy.deepcopy)

def _format_inr(price,currency):
 from backend.identity import format_inr
 return format_inr(price,currency)
def comparison(ids):
 if len(set(ids))!=len(ids):raise ValueError('Choose distinct products')
 by={p['id']:p for p in all_matches({},ids)}
 if len(by)!=len(ids):raise KeyError('Product not found')
 ps=[by[i] for i in ids]
 def row(name,func):return {'label':name,'values':[func(p) for p in ps]}
 def present(v):return str(v) if v is not None and v!='' else 'Not recorded'
 rows=[row('Brand',lambda p:present(p['brand'])),row('Model',lambda p:present(p['model'])),row('Recorded price',lambda p:_format_inr(p['price'],p['currency'])),row('Customer rating',lambda p:present(p['rating'])),row('Review count',lambda p:present(p['review_count']))]
 # Only attributes from this comparison, not a universal list.
 essential={
  'Smartphones':['processor','ram_gb','storage_gb','display_type','screen_inches','refresh_rate_hz','camera','battery_mah','charging_w','network','software_support'],
  'Laptops':['processor','graphics_card','ram_gb','storage_gb','storage_type','display_type','screen_inches','resolution','battery_life_h','weight_kg','operating_system','upgradeability','ports']}
 keys=list(dict.fromkeys(k for p in ps for k in essential.get(p['category'],[])))
 keys+=sorted(set().union(*(p['attributes'] for p in ps))-set(keys))
 for k in keys:
  rows.append(row(k.replace('_',' ').title(),lambda p,k=k:p['specs'].get(k,'Not recorded')))
 rows.extend([row('Documented strengths',lambda p: ', '.join(list(p['specs'].values())[:3]) or 'No additional features recorded'),row('Limitations',lambda p:'Review count not recorded' if p['review_count'] is None else 'Current availability unverified'),row('Value for money evidence',lambda p:'Price recorded; review count missing' if p['review_count'] is None else 'Price and review count recorded; see ranking score'),row('Recommended use (source)',lambda p: p['specs'].get('use_case','Not recorded')),row('Dataset source',lambda p:p['dataset'])])
 return {'products':ps,'rows':rows,'note':'Historical source records, not live offers. Missing information is not evidence of a worse product.'}

def session_get(sid,owner):
 if not sid:return None
 with transaction(readonly=True) as c:
  r=q(c,'SELECT owner_id,preferences FROM chat_sessions WHERE id=?',(sid,)).fetchone()
 if r is None:return None
 if r[0]!=owner:raise PermissionError('Session belongs to another account')
 return json.loads(r[1])
def session_save(sid,owner,preferences,ids=(),comp=(),epoch=None):
 new=sid is None;sid=sid or str(uuid.uuid4());stamp=now()
 with transaction() as c:
  guard_epoch(c,owner,epoch)
  if new:q(c,'INSERT INTO chat_sessions VALUES (?,?,?,?)',(sid,owner,j(preferences),stamp))
  else:
   updated=q(c,'UPDATE chat_sessions SET preferences=?,updated_at=? WHERE id=? AND (owner_id=? OR (owner_id IS NULL AND CAST(? AS TEXT) IS NULL)) RETURNING id',(j(preferences),stamp,sid,owner,owner)).fetchone()
   if updated is None:raise PermissionError('Session deleted or belongs to another account')
  # Session preferences remain session-local; long-term preferences use explicit workspace consent.
  if ids:q(c,'INSERT INTO recommendation_history VALUES (?,?,?,?,?)',(str(uuid.uuid4()),sid,j(list(ids)),j(preferences.get('criteria',{})),stamp))
  if comp:q(c,'INSERT INTO comparison_history VALUES (?,?,?,?)',(str(uuid.uuid4()),sid,j(list(comp)),stamp))
 return sid

def session_delete(sid,owner,epoch=None):
 with transaction() as c:
  guard_epoch(c,owner,epoch)
  # Parent lock prevents concurrent updates or history inserts racing the deletion.
  lock=' FOR UPDATE' if os.getenv('DATABASE_URL') else ''
  row=q(c,'SELECT owner_id FROM chat_sessions WHERE id=?'+lock,(sid,)).fetchone()
  if row is None:return False
  if row[0]!=owner:raise PermissionError('Session belongs to another account')
  for table in ('product_bundles','recommendation_history','comparison_history'):
   q(c,'DELETE FROM '+table+' WHERE session_id=?',(sid,))
  q(c,'DELETE FROM chat_sessions WHERE id=?',(sid,))
 return True

def session_record_bundles(sid,owner,bundles,epoch=None):
 with transaction() as c:
  guard_epoch(c,owner,epoch)
  lock=' FOR UPDATE' if os.getenv('DATABASE_URL') else ''
  # A no-op update acquires the parent lock on SQLite and protects deletion races.
  r=q(c,'UPDATE chat_sessions SET updated_at=updated_at WHERE id=? AND (owner_id=? OR (owner_id IS NULL AND CAST(? AS TEXT) IS NULL)) RETURNING id',(sid,owner,owner)).fetchone()
  if r is None:
   if q(c,'SELECT id FROM chat_sessions WHERE id=?'+lock,(sid,)).fetchone():raise PermissionError('Session belongs to another account')
   raise SessionMissing('Session not found')
  for b in bundles:q(c,'INSERT INTO product_bundles VALUES (?,?,?,?,?,?)',(str(uuid.uuid4()),sid,j([p['id'] for p in b['products']]),b['total'],b['currency'],now()))

if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--allow-postgres',action='store_true');parser.add_argument('--force',action='store_true');args=parser.parse_args()
 print('Normalized products:',migrate(args.allow_postgres,args.force))
