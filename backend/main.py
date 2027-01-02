from contextlib import asynccontextmanager
from pathlib import Path
import os,time,threading,json,logging,re
from urllib.parse import urlparse
from collections import defaultdict,deque
from dotenv import load_dotenv
from fastapi import FastAPI,HTTPException,Request,Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse,JSONResponse,StreamingResponse
from pydantic import BaseModel,Field,model_validator
from typing import Literal
from backend.catalog import ROOT,init,stats,load_file,transaction
from backend import master
from backend.master_api import router as master_router, ShoppingAction, validated
from backend.shopping import shopping_chat
from backend import v3,semantic
from backend.security import BodyLimit
from backend import monitoring
from backend.v3_api import router as v3_router
from backend.auth import optional_user,require_user
from backend.session_security import owner_for,epoch_for,StaleWorkspace,SessionMissing,GUEST_HEADER,EPOCH_HEADER
from backend.memory import init_memory,workspace,save_workspace,quota,web_quota,erase_workspace
from backend.experience_api import router as experience_router
from backend import chatbot_experience
load_dotenv(ROOT/'.env')
logger=logging.getLogger('shopsmart.cors')
# Known first-party frontends (README): production Vercel app + current
# staging preview + local dev. These are always allowed so a missing /
# stale FRONTEND_ORIGINS on Render cannot break the real frontend
# (2026-12-30 staging: preflight from shopsmartai-app.vercel.app -> 400).
# FRONTEND_ORIGINS adds further origins (e.g. a rotated Vercel preview).
# No wildcard is ever used; credentials stay disabled.
KNOWN_FRONTEND_ORIGINS=['https://shopsmartai-app.vercel.app']
DEV_FRONTEND_ORIGINS=['https://shopsmartai-9bjr6qpen-sumer7.vercel.app','http://localhost:5173','http://127.0.0.1:5173']
def parse_frontend_origins(raw):
 """Parse FRONTEND_ORIGINS robustly: comma/semicolon/space separated,
 optional quotes, trailing slash/path stripped, scheme+host lowercased,
 duplicates removed. Wildcards and malformed entries are dropped with a
 warning (never silently widened)."""
 out=[]
 for part in re.split(r'[,;\s]+',str(raw or '')):
  value=part.strip().strip('\"').strip("'").rstrip('/')
  if not value:continue
  if value=='*' or '*' in value:
   logger.warning('Ignoring wildcard FRONTEND_ORIGINS entry %r: wildcards are not allowed',value);continue
  parsed=urlparse(value)
  if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
   logger.warning('Ignoring invalid FRONTEND_ORIGINS entry %r: expected http(s)://host[:port]',value);continue
  origin=f'{parsed.scheme.lower()}://{parsed.hostname.lower()}'+(f':{parsed.port}' if parsed.port else '')
  if origin not in out:out.append(origin)
 return out
def frontend_origins(raw=None):
 configured=parse_frontend_origins(os.getenv('FRONTEND_ORIGINS','') if raw is None else raw)
 extra=DEV_FRONTEND_ORIGINS if os.getenv('SHOPSMART_ALLOW_DEV_ORIGINS')=='1' else []
 return list(dict.fromkeys(configured+KNOWN_FRONTEND_ORIGINS+extra))
@asynccontextmanager
async def lifespan(app):
 logger.info('Startup CORS allowed origins: %s',', '.join(origins))
 if os.getenv('DATABASE_URL'):
  # Production schema was migrated by the database owner. Runtime uses a scoped role.
  stats()
  if not master.ready():raise RuntimeError('Run the owner-approved master catalog migration before deploying 0.5')
  with transaction() as c:c.execute('SELECT epoch FROM workspace_epochs LIMIT 0') # owner-only V3.3 migration required
 else:
  init();init_memory()
  if not stats():
   f=ROOT/'catalog'/'products.jsonl'
   if f.exists():load_file(f)
  master.migrate()
  v3.ensure_schema()
 master.warm_cache_async()
 yield
ASSISTANT_VERSION='0.7.6'
# Interactive API docs enumerate every route/schema; keep them off in
# production unless the owner explicitly enables them for a session.
_DOCS_ENABLED=os.getenv('SHOPSMART_ENABLE_DOCS')=='1'
app=FastAPI(title='ShopSmart AI',version=ASSISTANT_VERSION,lifespan=lifespan,
 docs_url='/docs' if _DOCS_ENABLED else None,
 redoc_url='/redoc' if _DOCS_ENABLED else None,
 openapi_url='/openapi.json' if _DOCS_ENABLED else None)
origins=frontend_origins()
logger.info('CORS allowed origins (allow_credentials=False): %s',', '.join(origins))
# Chat/search JSON is 10-40KB of repetitive keys; gzip cuts it ~5x
# on the India->Oregon leg. minimum_size keeps tiny health/config
# responses uncompressed; compresslevel 6 is Starlette's default and
# cheap next to the ranking pass that produced the body. Streaming
# chat (NDJSON) is excluded by content-type handling in practice:
# GZipMiddleware buffers only when the client sends Accept-Encoding
# and the response is not already encoded -- status events are small
# The NDJSON chat stream is excluded: gzip buffering would delay the
# small status-first events that exist to show progress during a
# cold ranking pass.
class _GZipExceptStream(GZipMiddleware):
 async def __call__(self,scope,receive,send):
  if scope.get('path')=='/api/chat/stream':
   await self.app(scope,receive,send);return
  await super().__call__(scope,receive,send)
app.add_middleware(_GZipExceptStream,minimum_size=1024)
app.add_middleware(BodyLimit)
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT','DELETE','OPTIONS'],allow_headers=['Authorization','Content-Type',GUEST_HEADER,EPOCH_HEADER],allow_credentials=False)
@app.exception_handler(StaleWorkspace)
async def stale_workspace_handler(request,exc):return JSONResponse(status_code=409,content={'detail':str(exc)})
@app.exception_handler(SessionMissing)
async def missing_session_handler(request,exc):return JSONResponse(status_code=404,content={'detail':str(exc)})
class ChatRequest(BaseModel):
 message:str=Field(min_length=1,max_length=2000)
 preferences:dict=Field(default_factory=dict)
 language:str=Field(default='auto',pattern='^(auto|en|hi|te|hinglish)$')
 shopping_mode:str=Field(default='auto',pattern='^(auto|quick|guided|compare|advisor)$')
 history:list[dict]=Field(default_factory=list,max_length=12)
 recent_product_ids:list[str]=Field(default_factory=list,max_length=12)
 session_id:str|None=Field(default=None,pattern=r'^[0-9a-fA-F-]{36}$')
 action:ShoppingAction|None=None
 @model_validator(mode='after')
 def _bounded_payloads(self):
  for name,value in (('preferences',self.preferences),('history',self.history)):
   if len(json.dumps(value,ensure_ascii=False,default=str).encode())>16384:raise ValueError(name+' too large')
  return self
class CompareRequest(BaseModel):
 ids:list[str]=Field(min_length=2,max_length=5)
 @model_validator(mode='after')
 def _bounded_ids(self):
  if any(not 1<=len(i)<=150 for i in self.ids):raise ValueError('id too long')
  return self
 session_id:str|None=Field(default=None,pattern=r'^[0-9a-fA-F-]{36}$')
class EraseWorkspaceRequest(BaseModel):
 confirmation:Literal['ERASE_SHOPPING_DATA']
class WorkspaceRequest(BaseModel):
 sessions:list[dict]=Field(default_factory=list,max_length=30)
 saved:list[dict]=Field(default_factory=list,max_length=100)
 profile:dict=Field(default_factory=dict)
 recent:list[dict]=Field(default_factory=list,max_length=100)
 watches:list[dict]=Field(default_factory=list,max_length=50)
# Guests get a capped shared AI/search allowance. Bound anonymous request rates.
_guest=defaultdict(deque);_lock=threading.Lock()
def guest_limit(request,limit=20,key=None):
 # Key by guest device credential when present: behind Render every
 # visitor otherwise shares one proxy IP bucket and locks each other out.
 guest=request.headers.get(GUEST_HEADER,'')
 ip=key or (('guest:'+guest[:64]) if guest else (request.client.host if request.client else 'unknown'))
 now=time.monotonic()
 with _lock:
  q=_guest[ip]
  while q and now-q[0]>60:q.popleft()
  if len(q)>=limit:raise HTTPException(429,'Please wait a minute before sending another request')
  q.append(now)
  if len(_guest)>10000:
   for k in [k for k,v in _guest.items() if not v or now-v[-1]>60]:_guest.pop(k,None)
@app.middleware('http')
async def security_and_cache_headers(request,call_next):
 response=await call_next(request)
 # Backend-owned headers (audit SS-05/SS-06). The API serves JSON only, so a
 # deny-all CSP is safe here; /docs keeps working without it.
 response.headers.setdefault('X-Content-Type-Options','nosniff')
 response.headers.setdefault('X-Frame-Options','DENY')
 response.headers.setdefault('Referrer-Policy','no-referrer')
 response.headers.setdefault('Permissions-Policy','camera=(), microphone=(), geolocation=()')
 response.headers.setdefault('Strict-Transport-Security','max-age=31536000; includeSubDomains')
 if request.url.path.startswith('/api/') or request.url.path=='/health':
  response.headers.setdefault('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'")
 if response.status_code==200 and request.method=='GET' and (request.url.path in ('/api/categories','/api/datasets','/api/datasets/statistics','/api/config','/api/experience/status','/api/experience/retailers','/api/products','/api/products/search','/api/products/filters','/api/products/price-range','/api/brands','/api/v3/capabilities','/api/v3/archive-status') or request.url.path.startswith(('/api/categories/','/api/products/'))):
  # Slow-changing catalog data (static historical archive, prices
  # labelled unverified): brief shared caching softens cold starts
  # and repeat searches. Chat/workspace/compare are never cached
  # (no-store below); a catalog import is visible within max-age.
  response.headers.setdefault('Cache-Control','public, max-age=60, stale-while-revalidate=300')
 elif request.url.path.startswith('/api/'):
  response.headers.setdefault('Cache-Control','no-store')
 return response
EXPENSIVE_GET_PATHS=frozenset({'/api/products','/api/products/search','/api/products/filters','/api/products/price-range','/api/brands','/api/v3/archive-search'})
@app.middleware('http')
async def v3_request_guard(request,call_next):
 if request.url.path=='/api/v3/image-search':
  try:length=int(request.headers.get('content-length','0'))
  except ValueError:return JSONResponse(status_code=400,content={'detail':'Invalid content length'})
  if length>2_850_000:return JSONResponse(status_code=413,content={'detail':'Image request is too large'})
 if request.method=='GET' and request.url.path in EXPENSIVE_GET_PATHS and request.headers.get(GUEST_HEADER):
  # Catalog search/facets can take seconds on a cold scope and varied
  # queries bypass the public cache. Bound per-device bursts (the
  # frontend sends its guest device header on these paths); requests
  # without the header are not IP-limited because visitors share the
  # Render proxy IP and would lock each other out.
  try:guest_limit(request,limit=120,key='search:guest:'+request.headers.get(GUEST_HEADER,'')[:64])
  except HTTPException as e:return JSONResponse(status_code=e.status_code,content={'detail':e.detail},headers={'Retry-After':'60','Cache-Control':'no-store'})
 if request.method=='POST' and (request.url.path.startswith('/api/v3/') or request.url.path in ('/api/recommendations','/api/compare') or request.url.path.startswith('/api/experience/')):
  try:guest_limit(request,limit=60 if not request.url.path.startswith('/api/v3/') else 20)
  except HTTPException as e:return JSONResponse(status_code=e.status_code,content={'detail':e.detail},headers={'Retry-After':'60','Cache-Control':'no-store'})
 start=time.monotonic()
 try:
  response=await call_next(request);elapsed=time.monotonic()-start;monitoring.observe(request.url.path,elapsed,response.status_code)
  if elapsed>=2:logging.getLogger('shopsmart.perf').info('slow_request path=%s status=%s ms=%.0f',request.url.path,response.status_code,elapsed*1000)
  return response
 except Exception:
  logging.getLogger('shopsmart.errors').exception('unhandled path=%s method=%s',request.url.path,request.method)
  monitoring.observe(request.url.path,time.monotonic()-start,503);return JSONResponse(status_code=503,content={'detail':'Shopping service temporarily unavailable'},headers={'Cache-Control':'no-store'})
@app.get('/api/metrics')
def metrics(request:Request):return monitoring.report(request)
@app.get('/health')
def health():
 # Public liveness only: catalog count + the capability flags the
 # frontend reads. Provider configuration, cache internals and schema
 # readiness stay off this unauthenticated endpoint.
 return {'status':'ok','database':'Neon PostgreSQL' if os.getenv('DATABASE_URL') else 'SQLite local','catalog_count':sum(stats().values()),'assistant_version':ASSISTANT_VERSION,'semantic_index_configured':semantic.enabled(),'semantic_concept_search_configured':True,'historical_archive_search_configured':True}
@app.get('/api/categories')
def categories():return master.catalog_categories()
@app.get('/api/config')
def config():return {'auth_url':os.getenv('NEON_AUTH_BASE_URL',''),'guest_mode':'limited AI, catalog and web research; no account needed for chat','guest_header':GUEST_HEADER,'guest_credential':'Send a random 64-hex-character device credential in the guest header so guest sessions stay private to this browser; sign in only for cloud memory across devices','sign_in_required_for':['cloud workspace'],'web_search_configured':bool(os.getenv('TAVILY_API_KEY'))}
@app.get('/api/workspace')
def read_workspace(user=Depends(require_user)):return workspace(user)
@app.put('/api/workspace')
def write_workspace(req:WorkspaceRequest,request:Request,user=Depends(require_user)):
 payload=req.model_dump(exclude_unset=True)
 for key,default in (('sessions',[]),('saved',[]),('profile',{}),('recent',[])):
  payload.setdefault(key,default)
 if isinstance(payload.get('profile'),dict) and any(k in payload['profile'] for k in ('consent','personalRanking','personal_ranking','alertsConsent','alerts_consent','size','useCase','feedback','excludedBrands','memory')):
  # Signed-in cross-session memory rides the existing private workspace;
  # normalize known memory fields, preserve unrelated profile keys.
  # Legacy profiles without experience keys round-trip untouched.
  payload['profile']={**payload['profile'],**chatbot_experience.sanitize_memory(payload['profile'])}
 return save_workspace(user,payload,epoch_for(request,user))
@app.post('/api/workspace/erase')
def erase(req:EraseWorkspaceRequest,request:Request,user=Depends(require_user)):return erase_workspace(user,epoch_for(request,user))
@app.post('/api/chat')
def converse(req:ChatRequest,request:Request,user=Depends(optional_user)):
 try:
  owner=owner_for(request,user);epoch=epoch_for(request,user)
  guest_limit(request,key=('user:'+str(user)) if user else None)
  def reserve_ai():
   if not os.getenv('GROQ_API_KEY'):return False
   if user:return quota(user)
   return quota('__guest_ai__',limit_override=max(1,min(int(os.getenv('GUEST_AI_DAILY_LIMIT','30')),40)))
  if req.preferences.get('criteria') is not None:req.preferences['criteria']=validated(req.preferences['criteria'])
  result=shopping_chat(req.message,req.preferences,session_id=req.session_id,owner=owner,epoch=epoch,language=req.language,shopping_mode=req.shopping_mode,history=req.history,recent_ids=req.recent_product_ids,reserve_ai=reserve_ai,reserve_web=lambda:web_quota(user),action=req.action.model_dump(exclude_unset=True,exclude_none=True) if req.action else None)
  return chatbot_experience.enrich_chat_result(result,req.preferences)
 except PermissionError:raise HTTPException(403,'Session not accessible')
 except StaleWorkspace as e:raise HTTPException(409,str(e))
 except SessionMissing as e:raise HTTPException(404,str(e))
 except (ValueError,TypeError,KeyError) as e:raise HTTPException(400,'Invalid shopping request. Check inputs and try again.')
@app.post('/api/chat/stream')
def chat_stream(req:ChatRequest,request:Request,user=Depends(optional_user)):
 def events():
  # Status-first streaming: first event is emitted before any catalog
  # work. Answer text is not token-streamed (see STREAMING_STATUS):
  # it is rendered only after catalog grounding/guardrails pass.
  labels=chatbot_experience.stream_status_events()
  yield json.dumps({'type':'status','message':labels[0],'token_streaming':False})+'\n'
  try:
   # Run the grounded pipeline in a worker so honest progress statuses
   # can stream while it works; only the final event carries answer text.
   from concurrent.futures import ThreadPoolExecutor,TimeoutError as _Timeout
   with ThreadPoolExecutor(max_workers=1) as pool:
    future=pool.submit(converse,req,request,user)
    for label in labels[1:]:
     try:
      result=future.result(timeout=0.9);break
     except _Timeout:
      yield json.dumps({'type':'status','message':label,'token_streaming':False})+'\n'
    else:
     result=future.result()
   yield json.dumps({'type':'final','data':result},ensure_ascii=False)+'\n'
  except HTTPException as exc:
   yield json.dumps({'type':'error','status':exc.status_code,'message':str(exc.detail)[:180]})+'\n'
  except Exception:
   yield json.dumps({'type':'error','status':503,'message':'Shopping service unavailable. Please retry.'})+'\n'
 return StreamingResponse(events(),media_type='application/x-ndjson',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
@app.delete('/api/chat/sessions/{sid}')
def delete_session(sid:str,request:Request,user=Depends(optional_user)):
 try:
  if not master.session_delete(sid,owner_for(request,user),epoch_for(request,user)):raise HTTPException(404,'Session not found')
  return {'deleted':True}
 except PermissionError:raise HTTPException(403,'Session not accessible')
@app.get('/api/products')
def products(category:str|None=None,budget:float|None=None,q:str|None=None,min_price:float|None=None,max_price:float|None=None,brand:str|None=None,page:int=1,limit:int=40):
 if budget is not None and (not 0 < budget < 10000000):raise HTTPException(422,"Invalid budget")
 if q and len(q)>150:raise HTTPException(422,"Search query is too long")
 f=validated(dict(category=category,q=q,brand=brand,min_price=min_price,max_price=max_price if max_price is not None else budget,currency="INR"))
 if not 1<=page<=10000 or not 1<=limit<=100:raise HTTPException(422,"Invalid pagination")
 rows,total=master.paginated(f,page,limit)
 return rows
@app.post('/api/compare')
def compare(req:CompareRequest,request:Request,user=Depends(optional_user)):
 try:
  result=master.comparison(req.ids)
  if req.session_id:
   owner=owner_for(request,user);epoch=epoch_for(request,user)
   prefs=master.session_get(req.session_id,owner)
   if prefs is None:raise SessionMissing('Shopping conversation no longer exists. Start a new chat.')
   prefs['comparison_ids']=req.ids;master.session_save(req.session_id,owner,prefs,comp=req.ids,epoch=epoch)
  return result
 except PermissionError:raise HTTPException(403,'Session not accessible')
 except ValueError as e:raise HTTPException(422,str(e))
 except KeyError:raise HTTPException(404,'One or more catalog records do not exist')
app.include_router(master_router)
app.include_router(v3_router)
app.include_router(experience_router)
@app.get('/')
def home():return {'service':'ShopSmart AI API','health':'/health',**({'documentation':'/docs'} if _DOCS_ENABLED else {})}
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

