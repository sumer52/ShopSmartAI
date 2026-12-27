"""Validated evidence-only advanced shopping actions."""
from typing import Literal,Annotated
from fastapi import APIRouter,HTTPException,Depends
from pydantic import BaseModel,Field
from backend import v3,master
from backend.master_api import Criteria
from backend.auth import optional_user

router=APIRouter(prefix='/api/v3')
ID=Annotated[str,Field(min_length=1,max_length=150)]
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
class CompareRequest(BaseModel):
 ids:list[ID]=Field(min_length=2,max_length=5)
def product(pid):
 p=master.get_product(pid)
 if not p:raise HTTPException(404,'Product not found')
 return p
@router.get('/capabilities')
def capabilities():
 return {'modes':v3.MODES[1:],'schema_ready':v3.schema_ready(),'image_search':'blocked: no indexed images','voice':'browser speech recognition, if supported','review_summary':'blocked: no genuine review text','size_assistance':'blocked: no verified size charts','compatibility':'unknown unless evidence is stored','price_kind':'historical_dataset'}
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
 try:return v3.validate_image(req.image_base64,req.mime)
 except ValueError as e:raise HTTPException(422,str(e))
