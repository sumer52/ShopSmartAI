"""Validated evidence-only advanced shopping actions."""
from typing import Literal,Annotated
from fastapi import APIRouter,HTTPException,Depends,Response
from pydantic import BaseModel,Field
from backend import v3,master,evidence,voice,semantic
from backend.master_api import Criteria
from backend.auth import optional_user

router=APIRouter(prefix='/api/v3')
ID=Annotated[str,Field(min_length=1,max_length=150)]
class SemanticRequest(BaseModel):
 query:str=Field(min_length=2,max_length=150)
 criteria:Criteria=Field(default_factory=Criteria)
 limit:int=Field(default=5,ge=1,le=20)
class Related(BaseModel):
 product_id:ID
 criteria:Criteria=Field(default_factory=Criteria)
 kind:Literal['similar','cheaper','higher_rated']='similar'
class ProductPair(BaseModel):
 ids:list[ID]=Field(min_length=2,max_length=2)
class BundleRequest(BaseModel):
 categories:list[Annotated[str,Field(min_length=1,max_length=100)]]=Field(min_length=2,max_length=5)
 budget:float=Field(gt=0,le=1e7,allow_inf_nan=False)
 currency:str=Field(default='INR',pattern='^[A-Z]{3}$')
 product_id:ID|None=None
 session_id:str|None=Field(default=None,pattern=r'^[0-9a-fA-F-]{36}$')
class ImageRequest(BaseModel):
 mime:Literal['image/jpeg','image/png','image/webp']
 image_base64:str=Field(min_length=1,max_length=2800000)
 criteria:Criteria=Field(default_factory=Criteria)
class SizeRequest(BaseModel):
 measurements:dict[Literal['foot_length','chest','waist','hip','inseam','shoulder'],Annotated[float,Field(gt=0,le=300,allow_inf_nan=False)]]=Field(min_length=1,max_length=6)
class CompareRequest(BaseModel):
 ids:list[ID]=Field(min_length=2,max_length=5)
def product(pid):
 p=master.get_product(pid)
 if not p:raise HTTPException(404,'Product not found')
 return p
@router.get('/capabilities')
def capabilities():
 c=evidence.counts()
 return {'modes':v3.MODES[1:],'schema_ready':v3.schema_ready(),'evidence_schema_ready':evidence.ready(),'evidence_counts':c,'semantic_search':'configured' if semantic.enabled() else 'blocked: optional index not configured','image_carousel':'available' if c['images'] or c['image_links'] else 'blocked: no source images','image_search':'available' if c['images'] else 'blocked: no indexed images','voice':'browser speech recognition if supported; opt-in server transcription','review_summary':'available for imported reviews' if c['reviews'] or c['review_bundles'] else 'blocked: no genuine review text','size_assistance':'available for imported product-specific or official brand charts' if c['size_charts'] else 'blocked: no verified size charts','compatibility':'source evidence or explicit catalog model claim; otherwise unknown','price_kind':'historical_dataset'}
@router.get('/images/{image_id}')
def image(image_id:str):
 if not __import__('re').fullmatch('[0-9a-f]{64}',image_id):raise HTTPException(404,'Image not found')
 result=evidence.get_image(image_id)
 if not result:raise HTTPException(404,'Image not found')
 mime,raw=result
 return Response(raw,media_type=mime,headers={'Cache-Control':'public, max-age=3600','X-Content-Type-Options':'nosniff'})

@router.post('/semantic-search')
def semantic_search(req:SemanticRequest):
 try:return semantic.search(req.query,req.criteria.model_dump(exclude_none=True),req.limit)
 except ValueError as e:raise HTTPException(422,str(e))
 except (ImportError,OSError):raise HTTPException(503,'Meaning-based index unavailable; try exact catalog search')

@router.post('/related')
def related(req:Related):
 product(req.product_id)
 f=req.criteria.model_dump(exclude_none=True)
 return {'products':v3.related(req.product_id,f,req.kind),'price_kind':'historical_dataset'}
@router.get('/products/{pid}/pros-cons')
def pros_cons(pid:str):return v3.pros_cons(product(pid))
@router.get('/products/{pid}/reviews')
def reviews(pid:str):product(pid);return v3.reviews(pid)
@router.get('/products/{pid}/size')
def size(pid:str):product(pid);return v3.size_assistance(pid)
@router.post('/products/{pid}/size')
def match_size(pid:str,req:SizeRequest):product(pid);return v3.size_assistance(pid,req.measurements)
@router.post('/compatibility')
def compatibility(req:ProductPair):
 if len(set(req.ids))!=2:raise HTTPException(422,'Choose distinct products')
 for pid in req.ids:product(pid)
 return v3.compatibility(*req.ids)
@router.post('/tradeoffs')
def tradeoffs(req:CompareRequest):
 if len(set(req.ids))!=len(req.ids):raise HTTPException(422,'Choose distinct products')
 return {'tradeoffs':v3.tradeoffs([product(pid) for pid in req.ids])}
@router.post('/bundles')
def bundles(req:BundleRequest,user=Depends(optional_user)):
 required={}
 if req.product_id:
  p=product(req.product_id)
  if p['category'] not in req.categories:raise HTTPException(422,'Include the selected product category')
  required[p['category']]=p
 try:
  if req.session_id and master.session_get(req.session_id,user) is None:raise HTTPException(404,'Session not found')
  results=v3.bundles(req.categories,req.budget,req.currency,required)
  if req.session_id and v3.schema_ready():
   with master.transaction() as c:
    for b in results:master.q(c,'INSERT INTO product_bundles VALUES (?,?,?,?,?,?)',(__import__('uuid').uuid4().hex,req.session_id,master.j([p['id'] for p in b['products']]),b['total'],b['currency'],master.now()))
  return {'bundles':results,'message':'Catalog combinations, not actual purchases. Technical compatibility is unverified.'}
 except PermissionError:raise HTTPException(403,'Session not accessible')
 except ValueError as e:raise HTTPException(422,str(e))
@router.post('/image-search')
def image_search(req:ImageRequest):
 try:return v3.validate_image(req.image_base64,req.mime,req.criteria.model_dump(exclude_none=True))
 except ValueError as e:raise HTTPException(422,str(e))

@router.post('/voice')
def voice_input(req:voice.VoiceRequest,user=Depends(optional_user)):
 from backend.memory import quota
 import os
 if os.getenv('VOICE_TRANSCRIPTION_ENABLED','').lower()=='true' and os.getenv('GROQ_API_KEY') and not quota(user or '__guest_voice__',limit_override=20):raise HTTPException(429,'Speech quota reached')
 return voice.transcribe(req)
