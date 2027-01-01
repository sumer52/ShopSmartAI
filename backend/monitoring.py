"""Bounded, process-local operational metrics. No customer text, tokens or IDs."""
import hmac,os,threading,time,collections,math
from fastapi import HTTPException,Request
lock=threading.Lock();windows={k:collections.deque(maxlen=512) for k in ('search','recommendation','chat','voice','image','other')};counts=collections.Counter()
def observe(path,elapsed,status):
 key={'/api/products/search':'search','/api/recommendations':'recommendation','/api/chat':'chat','/api/chat/stream':'chat','/api/v3/voice':'voice','/api/v3/image-search':'image'}.get(path,'other')
 with lock:windows[key].append(round(elapsed*1000,2));counts[(key,'requests')]+=1;counts[(key,'errors')]+=int(status>=400)
def report(request:Request):
 token=os.getenv('METRICS_TOKEN','')
 if not token or not hmac.compare_digest(request.headers.get('Authorization',''),'Bearer '+token):raise HTTPException(403,'Metrics restricted')
 with lock:
  result={}
  for k,window in windows.items():
   values=sorted(window)
   result[k]={'requests':counts[k,'requests'],'errors':counts[k,'errors'],'sample_count':len(values),'p95_ms':values[max(0,math.ceil(len(values)*.95)-1)] if values else None,'max_ms':values[-1] if values else None}
 return {'scope':'process-local; stream timing is first response headers, not final token','endpoints':result}
