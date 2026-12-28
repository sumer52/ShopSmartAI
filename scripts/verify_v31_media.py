"""Verify real source files against an explicitly selected local catalog copy.
No fabricated products; reports never contain raw review text."""
import os,json,base64,io
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image
from backend import master,evidence
from backend.main import app
if not os.getenv('SQLITE_FILE') or os.getenv('DATABASE_URL'):raise SystemExit('Use isolated SQLite copy')
report=[]
client=TestClient(app)
with master.transaction() as c:
 rows=master.q(c,'SELECT id,product_id,source_url FROM evidence_images ORDER BY id').fetchall()
 charts=master.q(c,'SELECT product_id,chart FROM evidence_size_charts ORDER BY product_id').fetchall()
for image_id,pid,source in rows:
 try:
  img=client.get('/api/v3/images/'+image_id);assert img.status_code==200
  with Image.open(io.BytesIO(img.content)) as im:im.verify()
  product=client.get('/api/products/'+pid).json();assert '/api/v3/images/'+image_id in product['images']
  # Each case has an isolated test client address to avoid exhausting the production rate limiter.
  c=TestClient(app,client=(image_id[:12],5000))
  req={'mime':'image/jpeg','image_base64':base64.b64encode(img.content).decode(),'criteria':{'currency':'INR'}}
  d=c.post('/api/v3/image-search',json=req);assert d.status_code==200,d.text
  hits=d.json()['products'];assert pid in {x['id'] for x in hits},[x['id'] for x in hits]
  req['criteria']['max_price']=0
  d=c.post('/api/v3/image-search',json=req);assert d.status_code==200 and not d.json()['products']
  report.append({'feature':'real-image','id':image_id,'product_id':pid,'source_url':source,'status':'passed','matches':[x['id'] for x in hits]})
 except Exception as e:report.append({'feature':'real-image','id':image_id,'product_id':pid,'status':'failed','error':str(e)})
for pid,raw in charts:
 try:
  chart=json.loads(raw);row=chart['rows'][0];m={k:v[0] for k,v in row['ranges'].items()}
  c=TestClient(app,client=(pid,5000));d=c.post('/api/v3/products/'+pid+'/size',json={'measurements':m});assert d.status_code==200 and row['size'] in d.json()['matching_chart_sizes'],d.text
  assert d.json()['scope']=='brand_guidance';m['foot_length']+=.1;next_=c.post('/api/v3/products/'+pid+'/size',json={'measurements':m});assert next_.json()['status']=='between_sizes',next_.text
  report.append({'feature':'brand-guidance','product_id':pid,'status':'passed','scope':'brand_guidance'})
 except Exception as e:report.append({'feature':'brand-guidance','product_id':pid,'status':'failed','error':str(e)})
out={'catalog_count':sum(__import__('backend.catalog',fromlist=['stats']).stats().values()),'tested':len(report),'passed':sum(x['status']=='passed' for x in report),'results':report}
Path('artifacts/test-results').mkdir(parents=True,exist_ok=True)
Path('artifacts/test-results/real-media-tests.json').write_text(json.dumps(out,indent=2))
print(out['passed'],'/',out['tested'])
raise SystemExit(out['passed']!=out['tested'])
