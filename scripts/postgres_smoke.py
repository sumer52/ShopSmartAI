"""Integration smoke on a DISPOSABLE PostgreSQL database only.
CI creates an isolated service container. Never point this script at production.
"""
import argparse,os
from urllib.parse import urlparse
from backend.catalog import load_file,ingest,stats,transaction,adapt
from backend.memory import init_memory, erase_workspace, save_workspace, workspace, quota
from backend import master,v3,evidence
from backend.shopping import shopping_chat
from backend.session_security import StaleWorkspace,guard_epoch
from threading import Event
from concurrent.futures import ThreadPoolExecutor
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--archive');args=ap.parse_args()
 url=os.getenv('DATABASE_URL','');p=urlparse(url)
 if p.hostname not in ('127.0.0.1','localhost','postgres') or p.path not in ('/shopsmart_staging','/shopsmart_ci'):raise SystemExit('Refusing non-disposable database')
 if args.archive:load_file(args.archive)
 else:
  base={'category':'Fashion & Accessories','brand':'Puma','currency':'INR','source':'https://www.kaggle.com/datasets/example/fixture','license':'CC0','snapshot':'2025','product_url':'','rating':None}
  ingest([{**base,'id':f'{i:024x}','name':n,'price':pr,'specs':{'color':col,'size':'8'}} for i,n,pr,col in [(1,'Puma Men Black Running Shoes',1200,'Black'),(2,'Puma Men Blue Running Shoes',1600,'Blue')]])
 init_memory();master.migrate(allow_postgres=True);v3.ensure_schema();assert v3.schema_ready()
 count=master.dataset_statistics()['total_products'];assert count==sum(stats().values())
 first=shopping_chat('Puma running shoes');assert first['budget_slider']
 low=first['budget_slider']['min'];high=first['budget_slider']['max']
 result=shopping_chat('Apply budget',session_id=first['session_id'],action={'type':'budget','min_price':low,'max_price':high})
 assert result['products'] and all(p['brand'].lower()=='puma' and low<=p['price']<=high for p in result['products'])
 assert master.paginated({'category':'Footwear','currency':'INR'},1,1)[1]>0
 assert master.paginated({'q':'running shoes','category':'Footwear','currency':'INR'},1,1)[1]>0
 assert master.session_get(result['session_id'],None)['criteria']['max_price']==high
 adv=shopping_chat('shoes',shopping_mode='quick')
 assert adv['products'] and adv['shopping_mode']=='quick'
 r=shopping_chat('Apply selected filters',session_id=adv['session_id'],action={'type':'refine','brands':['Puma'],'sort':'price_desc'})
 if not args.archive:assert [x['price'] for x in r['products']]==[1600,1200]
 assert v3.reviews(adv['products'][0]['id'])['status']=='blocked'
 if not args.archive:
  import tempfile
  from pathlib import Path
  from PIL import Image
  pid=adv['products'][0]['id']
  source={'product_id':pid,'source_url':'https://example.test/postgres-fixture','author':'TEST','license':'CC0 (test fixture only)'}
  with tempfile.TemporaryDirectory() as t:
   Image.new('RGB',(12,12),'blue').save(Path(t)/'image.png')
   evidence.import_manifest(evidence.Manifest.model_validate({'images':[{**source,'file':'image.png'}],'reviews':[{**source,'review_text':'TEST fixture fit'}],'size_charts':[{**source,'measurement_type':'foot','unit':'cm','size_system':'UK','rows':[{'size':'8','ranges':{'foot_length':[25,26]}}]}]}),t)
   assert master.get_product(pid)['images'] and evidence.counts()['images']==1
   assert v3.reviews(pid)['imported_review_count']==1
   assert v3.size_assistance(pid,{'foot_length':25.5})['matching_chart_sizes']==['8']
 a=master.session_save(None,'pg-alice',{},[result['products'][0]['id']])
 b=master.session_save(None,'pg-bob',{})
 save_workspace('pg-alice',{'sessions':[{'title':'owned'}]})
 save_workspace('pg-bob',{'sessions':[{'title':'separate'}]})
 try:master.session_delete(a,'pg-bob');raise AssertionError('cross-owner deletion succeeded')
 except PermissionError:pass
 assert erase_workspace('pg-alice')['sessions_deleted']==1
 assert master.session_get(a,'pg-alice') is None and master.session_get(b,'pg-bob') is not None
 assert workspace('pg-bob')['data']['sessions'][0]['title']=='separate'
 try:master.session_save(a,'pg-alice',{});raise AssertionError('deleted session recreated')
 except PermissionError:pass
 assert quota('pg-alice',1) and not quota('pg-alice',1)
 # Real concurrent PostgreSQL connections; erase waits for committed writes
 # and the old generation is rejected after the transaction.
 owner='pg-concurrent';epoch=workspace(owner)['epoch'];locked=Event();release=Event()
 def write():
  with transaction() as c:
   guard_epoch(c,owner,epoch)
   c.execute(adapt('INSERT INTO workspaces(user_id,payload,updated_at) VALUES (?,?,?)'),(owner,'{"saved":["old"]}','test'))
   locked.set()
   if not release.wait(10):raise RuntimeError('writer synchronization timeout')
 with ThreadPoolExecutor(max_workers=2) as pool:
  w=pool.submit(write);assert locked.wait(10)
  d=pool.submit(erase_workspace,owner,epoch)
  release.set();w.result(timeout=15);erased=d.result(timeout=15)
 assert erased['epoch']!=epoch and workspace(owner)['data']['saved']==[]
 for mutate in (lambda:save_workspace(owner,{'saved':['stale']},epoch),lambda:master.session_save(None,owner,{},epoch=epoch),lambda:erase_workspace(owner,epoch)):
  try:mutate();raise AssertionError('stale account write accepted')
  except StaleWorkspace:pass
 assert master.session_save(None,owner,{},epoch=erased['epoch'])
 print('PASS: PostgreSQL workspace generation lock, concurrent erase, stale-write rejection, fresh generation')

 print(f'PASS: PostgreSQL schema, {count} records, structured/FTS search, budget and ranking, comparison, session memory')
if __name__=='__main__':main()
