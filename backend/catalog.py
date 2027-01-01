"""Deterministic normalization and portable catalog persistence."""
import csv, hashlib, io, json, os, queue, re, sqlite3, threading, time, zipfile
from pathlib import Path
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parents[1]
# Cache invalidators registered by higher layers (master.clear_cache).
# Legacy ingest writes products directly; with long catalog cache TTLs
# it must invalidate exactly like import/migration do. Registry avoids
# a circular import (master imports this module).
_cache_invalidators=[]
def register_cache_invalidator(fn):
 if fn not in _cache_invalidators:_cache_invalidators.append(fn)
CATEGORY_RULES=[
 ('Laptops',r'\blaptops?\b|\bnotebook\b|macbook|thinkpad|ideapad|vivobook|chromebook'),
 ('Smartphones',r'\bsmartphones?\b|\bmobile phones?\b|\biphone\b|\b5g\b.*\bphone\b|\bphones?\b'),
 ('Headphones',r'headphones?|earbuds?|earphones?|headsets?|airpods|neckband|tws'),
 ('Smartwatches',r'smart ?watch|fitness band'),
 ('Tablets',r'\btablets?\b|\bipad\b'),
 ('Cameras',r'\bcameras?\b|\bdslr\b'),
 ('Televisions',r'\btelevisions?\b|\bsmart tv\b|\bLED TV\b'),
 ('Appliances',r'refrigerators?|washing machines?|air conditioners?|air fryer|microwave|vacuum cleaner|mixer grinder|appliances?|water purifier'),
 ('Furniture',r'furniture|\bsofa\b|\bchairs?\b|\bdesks?\b|\bbeds?\b|wardrobe|mattress'),
 ('Computer Accessories',r'keyboards?|\bmouse\b|monitors?|ssd|hard drive|usb hub|routers?|printers?|gaming accessories|power bank|charger|cables?|speakers?'),
 ('Fashion & Accessories',r'clothing|fashion|\bshirts?\b|\bt-shirts?\b|\bshoes?\b|\bjeans\b|\bsaree\b|\bdress\b|\bkurta\b|\bbags?\b|footwear|\bsneakers?\b|\btrousers?\b|\bshorts\b|\bjackets?\b|\bshoppers?\b|\bhandbags?\b'),
 ('Beauty & Personal Care',r'beauty|cosmetic|shampoo|skin care|skincare|\bsoap\b|\blipstick\b|perfume|sunscreen|personal care|hair care'),
 ('Groceries',r'grocer|\bjuice\b|\bjuices\b|\brice\b|\btea\b|\bcoffee\b|\bfood\b|\bsnacks?\b|\bmilk\b|\bsugar\b|\bflour\b|\boils?\b|\bcereal\b|beverages'),
 ('Sports & Fitness',r'sports|fitness|dumbbell|yoga mat|cricket|football|badminton'),
 ('Home & Kitchen',r'kitchen|cookware|home decor|bedding|curtains?|\bplates?\b|\bbowls?\b|storage container'),
 ('Toys & Games',r'\btoys?\b|\bgames?\b|puzzles?'),
 ('Books & Stationery',r'\bbooks?\b|stationery|\bpens?\b|\bnotebooks?\b'),
 ('Other Electronics',r'electronic|\bbluetooth\b|\bwireless\b|\bsmart device\b'),
]
def category(text):
 for name,pattern in CATEGORY_RULES:
  if re.search(pattern,text,re.I): return name
 return 'Other'
def number(v):
 if v is None:return None
 s=str(v).strip().replace(',','').replace('₹','').replace('Rs.','').strip()
 if not re.fullmatch(r'\d+(?:\.\d+)?',s):return None
 n=float(s)
 return n if 0<n<10000000 else None
def clean(v,n=300):
 if v is None:return ''
 v=' '.join(str(v).split())
 return '' if v.lower() in {'nan','none','null','not available'} else v[:n]
def product(slug,license_,date,name,price,cat,brand='',specs=None,url='',source_id='',rating=None, currency='INR'):
 name=clean(name,250); price=number(price)
 if not name or price is None:return None
 specs={clean(k,60):clean(v,300) for k,v in (specs or {}).items() if clean(v)}
 pid=hashlib.sha256((slug+'|'+(source_id or name+'|'+str(price))).encode()).hexdigest()[:24]
 return dict(id=pid,name=name,category=cat,brand=clean(brand,100),price=price,currency=currency,specs=specs,source='https://www.kaggle.com/datasets/'+slug,license=license_,snapshot=date,product_url=clean(url,500) if str(url).startswith('https://') else '',rating=number(rating))
# Tiny Postgres connection pool (perf P1): every transaction() used to
# open a fresh Neon connection; a single chat turn opens dozens, and
# connect latency dominated on the small Render instance. Pool is
# bounded (default 4 idle, SHOPSMART_DB_POOL=0 disables) and discarded
# on error. SQLite is unpooled.
#
# 2026-12-31 cold-latency pass: pooled connections are autocommit, so
# read-only work (transaction(readonly=True): pool fetch, facets,
# categories, stats, hydrate) pays no BEGIN/COMMIT round-trips to Neon
# -- previously every read transaction committed, and _release rolled
# back again. Write transactions issue explicit BEGIN/COMMIT, so
# atomicity is unchanged. Idle connections are evicted after
# SHOPSMART_DB_IDLE_S (default 240s, before Neon free scale-to-zero at
# ~5min kills them server-side) and validated with SELECT 1 after
# >60s idle, so a dead pooled connection is replaced instead of
# failing the first user query that checks it out. TCP keepalives
# surface half-open sockets sooner. Prepared statements are disabled
# on Neon -pooler endpoints (PgBouncer transaction mode cannot hold
# them); direct endpoints keep psycopg's default auto-prepare.
_pool=queue.Queue();_pool_lock=threading.Lock();_pool_size=[0];_pool_url=[None]
_checkout_sem=[None];_checkout_max=[0];_checked_out=set()
class PoolExhausted(RuntimeError):pass
def _semaphore():
 m=_pool_max()
 with _pool_lock:
  if _checkout_sem[0] is None or _checkout_max[0]!=m:
   _checkout_sem[0]=threading.BoundedSemaphore(m);_checkout_max[0]=m
  return _checkout_sem[0]
def _pool_max():
 try:return max(0,min(8,int(os.getenv('SHOPSMART_DB_POOL','4'))))
 except ValueError:return 4
def _pool_idle_s():
 try:return max(30.0,float(os.getenv('SHOPSMART_DB_IDLE_S','240')))
 except ValueError:return 240.0
def _pg_connect(url):
 import psycopg
 from urllib.parse import urlparse
 def _ms(name,default):
  try:return max(0,min(120000,int(os.getenv(name,str(default)))))
  except ValueError:return default
 kwargs=dict(connect_timeout=15,autocommit=True,options=f"-c statement_timeout={_ms('SHOPSMART_STATEMENT_TIMEOUT_MS',20000)} -c lock_timeout={_ms('SHOPSMART_LOCK_TIMEOUT_MS',3000)}",
  keepalives=1,keepalives_idle=30,keepalives_interval=10,keepalives_count=3)
 if '-pooler' in (urlparse(url).hostname or ''):
  kwargs['prepare_threshold']=None
 return psycopg.connect(url,**kwargs)
def _discard(con):
 try:con.close()
 except Exception:pass
 with _pool_lock:_pool_size[0]=max(0,_pool_size[0]-1)
def connect():
 url=os.getenv('DATABASE_URL','')
 if url:
  sem=_semaphore() if _pool_max() else None
  if sem is not None:
   try:wait=max(0.0,min(30.0,float(os.getenv('SHOPSMART_POOL_WAIT_S','5'))))
   except ValueError:wait=5.0
   if not sem.acquire(timeout=wait):raise PoolExhausted('Database connection pool exhausted')
  try:
   con=_connect_pg(url)
  except BaseException:
   if sem is not None:sem.release()
   raise
  if sem is not None:
   with _pool_lock:_checked_out.add(id(con))
  return con
 db=Path(os.getenv('SQLITE_FILE',str(ROOT/'catalog'/'local.sqlite')))
 return sqlite3.connect(db,timeout=20)
def _connect_pg(url):
 if True:
  if _pool_max():
   with _pool_lock:
    if _pool_url[0]!=url:
     _pool_url[0]=url;_pool_size[0]=0
     while not _pool.empty():
      try:_pool.get_nowait()[0].close()
      except Exception:pass
   while True:
    try:con,released=_pool.get_nowait()
    except queue.Empty:break
    idle=time.monotonic()-released
    if con.closed or idle>_pool_idle_s():
     _discard(con);continue
    if idle>60:
     try:con.execute('SELECT 1').fetchone()
     except Exception:_discard(con);continue
    return con
  con=_pg_connect(url)
  if _pool_max():
   with _pool_lock:_pool_size[0]+=1
  return con
def _release(con,ok):
 with _pool_lock:
  checked=id(con) in _checked_out;_checked_out.discard(id(con))
 try:_release_inner(con,ok)
 finally:
  if checked and _checkout_sem[0] is not None:
   try:_checkout_sem[0].release()
   except ValueError:pass
def _release_inner(con,ok):
 url=os.getenv('DATABASE_URL','')
 if not url or not _pool_max():
  con.close();return
 if not ok or con.closed or _pool.qsize()>=_pool_max():
  _discard(con);return
 try:
  # Autocommit reads leave no open transaction; a write path that
  # already committed/rolled back is likewise clean. Roll back only
  # if a transaction is somehow still open (psycopg3 status check,
  # no round-trip when idle).
  from psycopg.pq import TransactionStatus
  if con.info.transaction_status!=TransactionStatus.IDLE:con.rollback()
  _pool.put_nowait((con,time.monotonic()))
 except Exception:
  _discard(con)
def adapt(sql):
 # Translate only actual bind markers, not question marks inside SQL literals.
 if not os.getenv('DATABASE_URL'):return sql
 return re.sub(r"'(?:''|[^'])*'|\?",lambda m:m.group(0) if m.group(0).startswith("'") else '%s',sql)
@contextmanager
def transaction(readonly=False):
 """Write transaction (explicit BEGIN/COMMIT on Postgres autocommit
 connections; implicit on SQLite), or readonly=True for pure SELECT
 work: no BEGIN/COMMIT/ROLLBACK round-trips, connection returns to
 the pool clean. Callers must not write inside readonly=True."""
 con=connect()
 pg=bool(os.getenv('DATABASE_URL'))
 try:
  if pg and not readonly:con.execute('BEGIN')
  yield con
  if not readonly:con.commit()
 except BaseException:
  if not readonly:
   try:con.rollback()
   except Exception:pass
  _release(con,False)
  raise
 else:
  _release(con,True)
def init():
 with transaction() as con:
  con.execute('CREATE TABLE IF NOT EXISTS products (id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, brand TEXT NOT NULL, price DOUBLE PRECISION NOT NULL, currency TEXT NOT NULL, payload TEXT NOT NULL, search_text TEXT NOT NULL)')
  con.execute('CREATE INDEX IF NOT EXISTS products_category_price ON products(category,currency,price)')
def ingest(rows):
 init()
 values=[(p['id'],p['name'],p['category'],p['brand'],p['price'],p['currency'],json.dumps(p,ensure_ascii=False), (p['name']+' '+p['brand']+' '+p['category']+' '+' '.join(p['specs'].values())).lower()) for p in rows]
 q=adapt('INSERT INTO products (id,name,category,brand,price,currency,payload,search_text) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,category=excluded.category,brand=excluded.brand,price=excluded.price,currency=excluded.currency,payload=excluded.payload,search_text=excluded.search_text')
 with transaction() as con:
  cur=con.cursor();cur.executemany(q,values)
 clear_stats_cache()
 for fn in _cache_invalidators:fn()
 return len(values)
_stats_cache={};_stats_lock=threading.Lock()
def clear_stats_cache():
 with _stats_lock:_stats_cache.clear()
def stats():
 # TTL-cached: /health and the legacy assistant called this GROUP BY
 # over all products on every request. The catalog is a static
 # archive; ingest() clears the cache, and the TTL (default matches
 # the 1800s pool TTL) bounds staleness from out-of-process writes.
 try:ttl=max(5.0,float(os.getenv('SHOPSMART_STATS_TTL_S','1800')))
 except ValueError:ttl=1800.0
 key=(os.getenv('SQLITE_FILE',''),
  hashlib.sha256(os.getenv('DATABASE_URL','').encode()).hexdigest())
 with _stats_lock:
  hit=_stats_cache.get(key)
  if hit and time.monotonic()-hit[0]<ttl:return dict(hit[1])
 with transaction(readonly=True) as con:
  result=dict(con.execute('SELECT category,COUNT(*) FROM products GROUP BY category ORDER BY category').fetchall())
 with _stats_lock:_stats_cache[key]=(time.monotonic(),result)
 return dict(result)
def find(category=None,budget=None,terms=None,ids=None,limit=250,ascending=False):
 clauses=[];args=[]
 if category:clauses.append('category=?');args.append(category)
 if budget is not None:clauses+=['currency=?','price<=?'];args+=['INR',budget]
 if ids:clauses.append('id IN ('+','.join('?' for _ in ids)+')');args+=list(ids)
 terms=[x for x in (terms or []) if x][:8]
 if terms:
  clauses.append('('+' OR '.join('search_text LIKE ?' for _ in terms)+')');args+=['%'+x.lower().replace('%','').replace('_','')+'%' for x in terms]
 q='SELECT payload FROM products'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY price '+('ASC' if ascending else 'DESC')+' LIMIT ?'
 with transaction(readonly=True) as con:
  rows=con.execute(adapt(q),args+[min(limit,1000)]).fetchall()
 return [json.loads(row[0]) for row in rows]
def load_file(path):
 with open(path,encoding='utf8') as f:return ingest(json.loads(l) for l in f if l.strip())
