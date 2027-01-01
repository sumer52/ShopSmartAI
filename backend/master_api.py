"""Validated public catalog API and administrator-only incremental imports."""
import hmac,json,os,math
from typing import Annotated,Literal
from fastapi import APIRouter,HTTPException,Query,Request,Depends
from pydantic import BaseModel,Field,model_validator
from backend import master

router=APIRouter(prefix='/api')
class NumericFilter(BaseModel):
 min:float|None=Field(default=None,ge=0,le=1e9,allow_inf_nan=False)
 max:float|None=Field(default=None,ge=0,le=1e9,allow_inf_nan=False)
 @model_validator(mode='after')
 def check(self):
  if self.min is None and self.max is None:raise ValueError('Specify a minimum or maximum')
  if self.min is not None and self.max is not None and self.min>self.max:raise ValueError('Invalid attribute range')
  return self
class Criteria(BaseModel):
 category:str|None=Field(default=None,max_length=100)
 subcategory:str|None=Field(default=None,max_length=160)
 product_type:str|None=Field(default=None,max_length=100)
 brand:str|None=Field(default=None,max_length=100)
 brands:list[Annotated[str,Field(min_length=1,max_length=100)]]=Field(default_factory=list,max_length=20)
 exclude_brands:list[Annotated[str,Field(min_length=1,max_length=100)]]=Field(default_factory=list,max_length=20)
 sort:Literal['recommended','price_asc','price_desc','rating','reviews','value','feature_match','discount']='recommended'
 currency:str|None=Field(default='INR',pattern='^[A-Z]{3}$')
 q:str|None=Field(default=None,max_length=150)
 min_price:float|None=Field(default=None,ge=0,le=1e7,allow_inf_nan=False)
 max_price:float|None=Field(default=None,ge=0,le=1e7,allow_inf_nan=False)
 min_rating:float|None=Field(default=None,ge=0,le=5,allow_inf_nan=False)
 exclude_attributes:dict[str,list[str]]=Field(default_factory=dict,max_length=20)
 priorities:list[Annotated[str,Field(min_length=1,max_length=40)]]=Field(default_factory=list,max_length=10)
 attributes:dict[str,str|list[str]|NumericFilter]=Field(default_factory=dict,max_length=30)
 @model_validator(mode='after')
 def check(self):
  if self.min_price is not None and self.max_price is not None and self.min_price>self.max_price:raise ValueError('Minimum price cannot exceed maximum price')
  for k,v in self.attributes.items():
   if not k or len(k)>80:raise ValueError('Invalid attribute key')
   vs=v if isinstance(v,list) else [v]
   if len(vs)>50 or any(isinstance(x,str) and (not x.strip() or len(x)>500) for x in vs):raise ValueError('Invalid attribute value')
  for k,vs in self.exclude_attributes.items():
   if not k or len(k)>80 or not vs or len(vs)>50 or any(not x.strip() or len(x)>500 for x in vs):raise ValueError('Invalid excluded attribute')
  return self
class RecommendRequest(Criteria):
 priorities:list[str]=Field(default_factory=list,max_length=10)
 exclude_ids:list[str]=Field(default_factory=list,max_length=500)
 limit:int=Field(default=5,ge=1,le=5)
class ImportMeta(BaseModel):
 dataset:str=Field(pattern=r'^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$',max_length=200)
 dataset_name:str|None=Field(default=None,max_length=300)
 author:str|None=Field(default=None,max_length=100)
 license:str=Field(min_length=1,max_length=150)
 snapshot:str=Field(min_length=1,max_length=100)
 original_files:list[str]=Field(default_factory=list,max_length=50)
 metadata_notes:str=Field(default='Imported mapped records; source information supplied by administrator.',max_length=1000)
 quality_status:str=Field(default='mapped import; source values only',max_length=100)
class ImportRequest(BaseModel):
 metadata:ImportMeta
 products:list[dict]=Field(min_length=1,max_length=5000)
class ShoppingAction(BaseModel):
 product_id:str|None=Field(default=None,pattern=r'^[a-zA-Z0-9_-]{1,150}$')
 type:str=Field(pattern='^(budget|refine|reset_filters|purchase_select|purchase_confirm|purchase_cancel)$')
 min_price:float|None=Field(default=None,ge=0,le=1e7,allow_inf_nan=False)
 max_price:float|None=Field(default=None,ge=0,le=1e7,allow_inf_nan=False)
 brand:str|None=Field(default=None,max_length=100)
 brands:list[Annotated[str,Field(min_length=1,max_length=100)]]|None=Field(default=None,max_length=20)
 exclude_brands:list[Annotated[str,Field(min_length=1,max_length=100)]]|None=Field(default=None,max_length=20)
 sort:Literal['recommended','price_asc','price_desc','rating','reviews','value','feature_match','discount']|None=None
 product_type:str|None=Field(default=None,max_length=100)
 attributes:dict[str,str|list[str]|NumericFilter]|None=None
 @model_validator(mode='after')
 def check(self):
  if self.type=='budget' and (self.min_price is None or self.max_price is None):raise ValueError('Both budget handles are required')
  if self.type=='purchase_select' and not self.product_id:raise ValueError('Product ID required')
  if self.type!='purchase_select' and self.product_id:raise ValueError('Unexpected product ID')
  Criteria.model_validate(self.model_dump(exclude_none=True,exclude={'type','product_id'}))
  return self

def validated(f):
 try:return Criteria.model_validate(f).model_dump(exclude_none=True)
 except Exception:raise HTTPException(422,'Invalid catalog criteria')
def query_filter(category:str|None=Query(None,max_length=100),subcategory:str|None=Query(None,max_length=160),product_type:str|None=Query(None,max_length=100),brand:str|None=Query(None,max_length=100),currency:str='INR',q:str|None=Query(None,max_length=150),min_price:float|None=None,max_price:float|None=None,min_rating:float|None=None,attributes:str|None=Query(None,max_length=8000),brands:str|None=Query(None,max_length=3000),exclude_brands:str|None=Query(None,max_length=3000),exclude_attributes:str|None=Query(None,max_length=8000),sort:str='recommended'):
 try:a=json.loads(attributes) if attributes else {}; b=json.loads(brands) if brands else []; ex=json.loads(exclude_brands) if exclude_brands else []; ea=json.loads(exclude_attributes) if exclude_attributes else {}
 except (ValueError,TypeError):raise HTTPException(422,'attributes must be JSON')
 return validated(dict(category=category,subcategory=subcategory,product_type=product_type,brand=brand,currency=currency,q=q,min_price=min_price,max_price=max_price,min_rating=min_rating,attributes=a,brands=b,exclude_brands=ex,exclude_attributes=ea,sort=sort))

@router.get('/categories/{id}/subcategories')
def subcategories(id:str):
 rows=master.subcategories(id)
 if not rows:raise HTTPException(404,'Category not found')
 return rows
@router.get('/categories/{id}/attributes')
def attributes(id:str,product_type:str|None=None):
 if not master.subcategories(id):raise HTTPException(404,'Category not found')
 return master.facets({'category':id,'product_type':product_type,'currency':'INR'})['attributes']
@router.get('/brands')
def brands(f:dict=Depends(query_filter)):return master.facets(f)['brands']
@router.get('/products/filters')
def filters(f:dict=Depends(query_filter)):return master.facets(f)
@router.get('/products/price-range')
def price_range(f:dict=Depends(query_filter)):
 scope={k:v for k,v in f.items() if k not in ('min_price','max_price')}
 return {'ranges':master.price_ranges(scope),'count':master.count_matches(f),'currency':f.get('currency')}
@router.get('/products/search')
def search(f:dict=Depends(query_filter),page:int=Query(1,ge=1,le=10000),limit:int=Query(24,ge=1,le=100)):
 rows,total=master.paginated(f,page,limit)
 return {'items':rows,'total':total,'page':page,'limit':limit,'price_kind':'historical_dataset'}
@router.get('/products/{id}')
def product(id:str):
 p=master.get_product(id)
 if not p:raise HTTPException(404,'Product not found')
 return p
@router.post('/recommendations')
def recommendations(req:RecommendRequest):
 f=req.model_dump(exclude={'priorities','exclude_ids','limit'},exclude_none=True)
 if not (f.get('category') or f.get('q')):raise HTTPException(422,'Specify a category or product query')
 try:rows,count=master.recommend(f,req.priorities,req.exclude_ids,req.limit)
 except ValueError as e:raise HTTPException(422,str(e))
 return {'products':rows,'total':count,'comparison':master.comparison([p['id'] for p in rows]) if len(rows)>1 else None,'price_kind':'historical_dataset'}
@router.get('/datasets')
def datasets():
 return master.dataset_statistics()['datasets']
@router.get('/datasets/statistics')
def statistics():
 return master.dataset_statistics()
@router.post('/datasets/import')
def import_dataset(req:ImportRequest,request:Request):
 secret=os.getenv('CATALOG_IMPORT_TOKEN','')
 if not secret:raise HTTPException(503,'Dataset import is not enabled')
 if not hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+secret):raise HTTPException(403,'Administrator import token required')
 try:return master.import_records(req.products,req.metadata.model_dump(exclude_none=True))
 except (ValueError,KeyError,TypeError) as e:raise HTTPException(422,str(e))
