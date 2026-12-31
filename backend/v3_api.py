"""Validated evidence-only advanced shopping actions."""
from typing import Literal,Annotated
from fastapi import APIRouter,HTTPException,Depends,Response,Request,Query
from pydantic import BaseModel,Field
from backend import v3,master,evidence,voice,semantic,visual
from backend.master_api import Criteria
from backend.auth import optional_user
from backend.session_security import owner_for,epoch_for,SessionMissing
from backend.chatbot_experience import voice_confidence,review_evidence_status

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
 return {'modes':v3.MODES[1:],'schema_ready':v3.schema_ready(),'evidence_schema_ready':evidence.ready(),'evidence_counts':c,'semantic_search':'configured' if semantic.enabled() else 'documented device-use concept fallback; optional index not configured','image_carousel':'available' if c['images'] or c['image_links'] else 'blocked: no source images','image_search':'available' if c['images'] else 'blocked: no indexed images','visual_model':'optional CLIP configured; legacy fallback' if visual.configured() else 'legacy local colour/layout matcher','voice':'browser speech recognition if supported; opt-in server transcription','review_summary':('insufficient_evidence gate: summaries need >=5 permitted individual reviews from >=2 sources per product' if c['reviews'] or c['review_bundles'] else 'blocked: no genuine review text; insufficient evidence'),'size_assistance':'available for imported product-specific or official brand charts' if c['size_charts'] else 'blocked: no verified size charts','compatibility':'source evidence or explicit catalog model claim; otherwise unknown','price_kind':'historical_dataset'}
@router.get('/images/{image_id}')
def image(image_id:str):
 if not __import__('re').fullmatch('[0-9a-f]{64}',image_id):raise HTTPException(404,'Image not found')
 result=evidence.get_image(image_id)
 if not result:raise HTTPException(404,'Image not found')
 mime,raw=result
 return Response(raw,media_type=mime,headers={'Cache-Control':'public, max-age=3600','X-Content-Type-Options':'nosniff'})

@router.get('/archive-status')
def archive_status():
 from backend.historical_archive import status
 return status()
@router.get('/archive-search')
def archive_search(category:Literal['Smartphones','Laptops'],q:str=Query('',max_length=150),brand:str|None=Query(None,min_length=1,max_length=100),max_price:float|None=Query(None,gt=0,le=1e7,allow_inf_nan=False),limit:int=Query(20,ge=1,le=50),offset:int=Query(0,ge=0,le=10000)):
 from backend.historical_archive import search
 return search(category,q,brand,max_price,limit,offset)

@router.get('/review-credibility-status')
def review_credibility_status():
 from backend.review_rank import status
 return status()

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
def bundles(req:BundleRequest,request:Request,user=Depends(optional_user)):
 required={}
 if req.product_id:
  p=product(req.product_id)
  if p['category'] not in req.categories:raise HTTPException(422,'Include the selected product category')
  required[p['category']]=p
 try:
  if req.session_id:
   owner=owner_for(request,user);epoch=epoch_for(request,user)
   if master.session_get(req.session_id,owner) is None:raise SessionMissing('Session not found')
  results=v3.bundles(req.categories,req.budget,req.currency,required)
  if req.session_id and v3.schema_ready():
   master.session_record_bundles(req.session_id,owner,results,epoch)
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
 result=voice.transcribe(req,reserve=lambda:quota(user or '__guest_voice__',limit_override=20))
 # Provider returns no confidence: report band 'unknown', never invent one.
 result['confidence']=voice_confidence(result.get('transcript',''),None,req.language)
 return result
