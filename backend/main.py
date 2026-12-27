from contextlib import asynccontextmanager
from pathlib import Path
import os,time,threading
from collections import defaultdict,deque
from dotenv import load_dotenv
from fastapi import FastAPI,HTTPException,Request,Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from backend.catalog import ROOT,init,stats,find,load_file
from backend.assistant import chat
from backend.product_search import search_catalog
from backend.auth import optional_user,require_user
from backend.memory import init_memory,workspace,save_workspace,quota,web_quota
load_dotenv(ROOT/'.env')
@asynccontextmanager
async def lifespan(app):
 if os.getenv('DATABASE_URL'):
  # Production schema was migrated by the database owner. Runtime uses a scoped role.
  stats()
 else:
  init();init_memory()
  if not stats():
   f=ROOT/'catalog'/'products.jsonl'
   if f.exists():load_file(f)
 yield
app=FastAPI(title='ShopSmart AI',version='0.4.0',lifespan=lifespan)
origins=[x.strip() for x in os.getenv('FRONTEND_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT','OPTIONS'],allow_headers=['Authorization','Content-Type'],allow_credentials=False)
class ChatRequest(BaseModel):
 message:str=Field(min_length=1,max_length=2000)
 preferences:dict=Field(default_factory=dict)
 language:str=Field(default='auto',pattern='^(auto|en|hi|te)$')
 history:list[dict]=Field(default_factory=list,max_length=12)
 recent_product_ids:list[str]=Field(default_factory=list,max_length=12)
class CompareRequest(BaseModel):
 ids:list[str]=Field(min_length=2,max_length=4)
class WorkspaceRequest(BaseModel):
 sessions:list[dict]=Field(default_factory=list,max_length=30)
 saved:list[dict]=Field(default_factory=list,max_length=100)
 profile:dict=Field(default_factory=dict)
# Guests get a capped shared AI/search allowance. Bound anonymous request rates.
_guest=defaultdict(deque);_lock=threading.Lock()
def guest_limit(request):
 ip=request.client.host if request.client else 'unknown';now=time.monotonic()
 with _lock:
  q=_guest[ip]
  while q and now-q[0]>60:q.popleft()
  if len(q)>=20:raise HTTPException(429,'Please wait a minute before sending another request')
  q.append(now)
  if len(_guest)>10000:
   for k in [k for k,v in _guest.items() if not v or now-v[-1]>60]:_guest.pop(k,None)
@app.get('/health')
def health():return {'status':'ok','database':'Neon PostgreSQL' if os.getenv('DATABASE_URL') else 'SQLite local','catalog_count':sum(stats().values()),'groq_configured':bool(os.getenv('GROQ_API_KEY')),'auth_configured':bool(os.getenv('NEON_AUTH_BASE_URL')),'web_search_configured':bool(os.getenv('TAVILY_API_KEY')),'assistant_version':'0.4.0','retrieval':'hybrid structured + full-text RAG'}
@app.get('/api/categories')
def categories():return [{'name':k,'count':v} for k,v in stats().items()]
@app.get('/api/config')
def config():return {'auth_url':os.getenv('NEON_AUTH_BASE_URL',''),'guest_mode':'limited AI, catalog and web research','web_search_configured':bool(os.getenv('TAVILY_API_KEY'))}
@app.get('/api/workspace')
def read_workspace(user=Depends(require_user)):return workspace(user)
@app.put('/api/workspace')
def write_workspace(req:WorkspaceRequest,user=Depends(require_user)):return save_workspace(user,req.model_dump())
@app.post('/api/chat')
def converse(req:ChatRequest,request:Request,user=Depends(optional_user)):
 try:
  if not user:guest_limit(request)
  def reserve_ai():
   if not os.getenv('GROQ_API_KEY'):return False
   if user:return quota(user)
   return quota('__guest_ai__',limit_override=max(1,min(int(os.getenv('GUEST_AI_DAILY_LIMIT','30')),40)))
  return chat(req.message,req.preferences,language=req.language,history=req.history,recent_ids=req.recent_product_ids,reserve_ai=reserve_ai,reserve_web=lambda:web_quota(user))
 except (ValueError,TypeError,KeyError):raise HTTPException(400,'Invalid preference context')
@app.get('/api/products')
def products(category:str|None=None,budget:float|None=None,q:str|None=None):
 if budget is not None and (not 0 < budget < 10000000):raise HTTPException(422,"Invalid budget")
 if q and len(q)>150:raise HTTPException(422,"Search query is too long")
 return search_catalog(q or "",category,budget,limit=40)
@app.post('/api/compare')
def compare(req:CompareRequest):
 if len(set(req.ids))!=len(req.ids):raise HTTPException(422,'Choose distinct products')
 by_id={p['id']:p for p in find(ids=req.ids,limit=4)}
 products=[by_id[i] for i in req.ids if i in by_id]
 if len(products)!=len(req.ids):raise HTTPException(404,'One or more catalog records do not exist')
 fields=sorted(set().union(*(p['specs'] for p in products)))
 return {'products':products,'rows':[{'label':'Recorded price','values':[f"{p['currency']} {p['price']:,.0f}" for p in products]}]+[{'label':k.replace('_',' ').title(),'values':[p['specs'].get(k,'Unknown') for p in products]} for k in fields],'note':'Historical records; unknown is not a poor specification. No current availability is implied.'}
@app.get('/')
def home():return {'service':'ShopSmart AI API','documentation':'/docs','health':'/health'}
# Vercel serves the production frontend. Keep local single-origin development available.
dist=ROOT/'frontend'/'dist'
if dist.exists():
 @app.get('/app')
 def app_home():return FileResponse(dist/'index.html')
 @app.get('/shopsmart.svg',include_in_schema=False)
 def brand_logo():return FileResponse(dist/'shopsmart.svg',media_type='image/svg+xml')
 @app.get('/apple-touch-icon.png',include_in_schema=False)
 def touch_icon():return FileResponse(dist/'apple-touch-icon.png',media_type='image/png')
 app.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')

