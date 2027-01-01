"""Local actual-catalog HTTP baseline. No production or provider calls."""
import os,json,time,platform,resource,concurrent.futures
from pathlib import Path
from fastapi.testclient import TestClient
from backend.main import app
from backend import master
from backend.catalog import stats
if not os.getenv('SQLITE_FILE') or os.getenv('DATABASE_URL'):raise SystemExit('Explicit local catalog copy required')
work=[('Footwear',2000),('Clothing',1500),('Smartphones',30000),('Laptops',50000),('Televisions',40000),('Groceries',1000)]*4
def quant(rows):
 s=sorted(rows);return {f'p{p}_ms':round(s[min(len(s)-1,max(0,__import__('math').ceil(len(s)*p/100)-1))]*1000,2) for p in (50,95,99)}
def call(item):
 op,(cat,budget)=item;start=time.monotonic()
 try:
  c=TestClient(app)
  r=c.get('/api/products/search',params={'category':cat,'currency':'INR','max_price':budget}) if op=='search' else c.post('/api/recommendations',json={'category':cat,'currency':'INR','max_price':budget})
  success=r.status_code==200
 except Exception:success=False
 return op,time.monotonic()-start,success
runs=[]
for concurrency in (1,4,8):
 master.clear_cache();start=time.monotonic();cpu=time.process_time()
 jobs=[(op,x) for x in work for op in ('search','recommendation')]
 with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as p:rows=list(p.map(call,jobs))
 elapsed=time.monotonic()-start
 result={'concurrency':concurrency,'requests':len(rows),'errors':sum(not x[2] for x in rows),'elapsed_seconds':round(elapsed,3),'throughput_rps':round(len(rows)/elapsed,2),'cpu_seconds':round(time.process_time()-cpu,2),'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
 for op in ('search','recommendation'):result[op]=quant([x[1] for x in rows if x[0]==op])
 runs.append(result);print(result,flush=True)
report={'environment':{'python':platform.python_version(),'platform':platform.platform(),'cpu_count':os.cpu_count(),'catalog_records':sum(stats().values()),'database':'local SQLite','workload':'24 search + 24 recommendation requests per concurrency, 6 category/price pairs, cold cache at each level, repeated workload','provider_calls':0},'runs':runs}
Path('artifacts/test-results/performance.json').write_text(json.dumps(report,indent=2))
