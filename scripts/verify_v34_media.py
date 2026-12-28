"""Actual catalog integration; input images from permitted source (not fixtures).
Holdout evaluation excludes every listing association of the query original image.
"""
import argparse,base64,io,json,os,hashlib,time
from collections import defaultdict
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image,ImageOps
from backend import master,evidence,visual
from backend.main import app

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--legacy',action='store_true',help='Do not load or execute the optional ONNX runtime');a=p.parse_args()
 if not os.getenv('SQLITE_FILE') or os.getenv('DATABASE_URL'):raise SystemExit('Use isolated catalogue')
 if a.legacy:
  os.environ.pop('SHOPSMART_VISUAL_MODEL',None);os.environ.pop('SHOPSMART_VISUAL_INDEX',None)
 model_name=evidence.MODEL if a.legacy else visual.MODEL
 client=TestClient(app)
 with master.transaction() as c:
  rows=master.q(c,'SELECT id,product_id,source_url,sha256 FROM evidence_images ORDER BY id').fetchall()
  charts=master.q(c,'SELECT product_id,chart FROM evidence_size_charts ORDER BY product_id').fetchall()
 cases=[];all_matches=defaultdict(set);photos={};holdout=[]
 for i,pid,url,h in rows:all_matches[h].add(pid)
 for i,pid,url,h in rows:
  case={'image_id':i,'product_id':pid,'source_url':url,'sha256':h}
  try:
   raw=client.get('/api/v3/images/'+i);assert raw.status_code==200
   with Image.open(io.BytesIO(raw.content)) as im:im.verify()
   product=client.get('/api/products/'+pid).json();assert '/api/v3/images/'+i in product['images']
   c=TestClient(app,client=(i[:12],5000))
   req={'mime':'image/jpeg','image_base64':base64.b64encode(raw.content).decode(),'criteria':{'currency':'INR'}}
   started=time.monotonic();d=c.post('/api/v3/image-search',json=req);case['search_ms']=round((time.monotonic()-started)*1000,2);assert d.status_code==200,d.text
   results=d.json();hits=[v['id'] for v in results['products']]
   assert results['model']==model_name,results
   assert pid in hits, hits
   req['criteria']['max_price']=0
   denied=c.post('/api/v3/image-search',json=req);assert denied.status_code==200 and not denied.json()['products']
   case.update(status='passed',matches=hits,shared_photo=len(all_matches[h])>1)
   photos[h]=raw.content
  except Exception as e:case.update(status='failed',error=str(e))
  cases.append(case)
 # Independently held-out image retrieval; only other source photos remain.
 if a.legacy:
  with master.transaction() as c:stored=master.q(c,'SELECT product_id,sha256,descriptor FROM evidence_images').fetchall()
  for h,raw in photos.items():
   _,q=evidence.image_data(raw,'image/jpeg');scores={}
   for pid,digest,descriptor in stored:
    if digest==h:continue
    v=json.loads(descriptor)
    dist=.7*sum(abs(x-y) for x,y in zip(q[:192],v[:192]))/192+.3*sum(abs(x-y) for x,y in zip(q[192:],v[192:]))/6
    scores[pid]=max(scores.get(pid,0),1-dist)
   rank=[pid for pid,score in sorted(scores.items(),key=lambda kv:(-kv[1],kv[0])) if score>=.65][:5]
   hits=all_matches[h]
   holdout.append({'sha256':h,'source_products':sorted(hits),'top5':rank,'top1_hit':bool(rank and rank[0] in hits),'top5_hit':bool(set(rank)&hits),'shared_photo':len(hits)>1})
 if not a.legacy:
  import numpy as np
  model=Path(os.environ['SHOPSMART_VISUAL_MODEL']);index=Path(os.environ['SHOPSMART_VISUAL_INDEX'])
  ids,hashes,vectors=visual.load_index(str(index),index.stat().st_mtime_ns,str(model),model.stat().st_mtime_ns)
  pid_by_id={r[0]:r[1] for r in rows}
  for h,raw in photos.items():
   q=visual.vector(raw,model);scores=vectors@q;order=np.argsort(-scores);rank=[]
   for ix in order:
    if hashes[ix]==h or scores[ix]<.60:continue
    pid=pid_by_id[str(ids[ix])]
    if pid not in rank:rank.append(pid)
   hits=all_matches[h];holdout.append({'sha256':h,'source_products':sorted(hits),'top5':rank[:5],'top1_hit':bool(rank and rank[0] in hits),'top5_hit':bool(set(rank[:5])&hits),'shared_photo':len(hits)>1})
 checks=[]
 for pid,raw in charts:
  chart=json.loads(raw)
  for i,row in enumerate(chart['rows']):
   m={k:(v[0]+v[1])/2 for k,v in row['ranges'].items()}
   c=TestClient(app,client=(pid+str(i),5000));d=c.post('/api/v3/products/'+pid+'/size',json={'measurements':m})
   result=d.json();ok=d.status_code==200 and row['size'] in result.get('matching_chart_sizes',[]) and result.get('scope')=='brand_guidance' and chart['size_system'] in result.get('message','')
   checks.append({'product_id':pid,'size':row['size'],'measurements':m,'status':'passed' if ok else 'failed','actual':result.get('matching_chart_sizes'),'size_system':chart['size_system']})
 out={'model':model_name,'image_associations':len(rows),'distinct_source_images':len(all_matches),'products':len(set(r[1] for r in rows)),'image_cases':cases,'image_tests_passed':sum(x['status']=='passed' for x in cases),'holdout':holdout,'holdout_top1':sum(r['top1_hit'] for r in holdout),'holdout_top5':sum(r['top5_hit'] for r in holdout),'size_cases':checks,'size_tests_passed':sum(r['status']=='passed' for r in checks),'limits':'Exact-source matches and held-out photos from ten historical listing IDs only. Similarity is not SKU recognition. No real-time prices.'}
 a.report.write_text(json.dumps(out,indent=2,ensure_ascii=False))
 print({k:v for k,v in out.items() if k not in ('image_cases','holdout','size_cases')});print('size_cases',len(checks),'holdout_cases',len(holdout))
 raise SystemExit(out['image_tests_passed']!=len(rows) or out['size_tests_passed']!=len(checks))
if __name__=='__main__':main()
