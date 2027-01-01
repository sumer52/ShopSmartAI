"""Provider-ready authorized feed staging. Never scrapes or contacts a retailer.
Requires written authorization covering the use case, storage and display.
Feed IDs are retailer-specific; do not merge across retailers without evidence.
The legacy catalog and historical prices remain untouched.
"""
from datetime import datetime,timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from backend import master
from backend.purchase import retailer_link
import json
from pathlib import Path

class AuthorizedOffer(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    retailer:Literal['Flipkart','Amazon India']
    external_id:str=Field(min_length=1,max_length=150)
    title:str=Field(min_length=1,max_length=300)
    category:Literal['Smartphones','Laptops']
    brand:str|None=Field(default=None,max_length=100)
    model:str|None=Field(default=None,max_length=150)
    variant:str|None=Field(default=None,max_length=250)
    canonical_product_id:str|None=Field(default=None,max_length=150)
    price:float|None=Field(default=None,gt=0,le=1e7,allow_inf_nan=False)
    original_price:float|None=Field(default=None,gt=0,le=1e7,allow_inf_nan=False)
    currency:Literal['INR']='INR'
    product_url:str=Field(max_length=2000)
    available:bool|None=None
    specifications:dict[str,str]=Field(default_factory=dict,max_length=60)
    observed_at:datetime
    authorization_ref:str=Field(min_length=8,max_length=300)
    @model_validator(mode='after')
    def validate_evidence(self):
        link=retailer_link(self.product_url)
        if not link or link[0]!=self.retailer:raise ValueError('Invalid retailer product link')
        if self.observed_at.tzinfo is None or self.observed_at>datetime.now(timezone.utc):raise ValueError('Observation time must include timezone and not be in the future')
        if self.original_price and self.price and self.original_price<self.price:raise ValueError('Original price smaller than listed price')
        if any(len(k)>100 or len(v)>500 for k,v in self.specifications.items()):raise ValueError('Oversized specification')
        return self

def init_storage():
    with master.transaction() as conn:
        for sql in Path(__file__).with_name('migrations').joinpath('v4_retailer.sql').read_text().split(';'):
            if sql.strip():conn.execute(sql)

def ingest(records,*,authorization_confirmed=False):
    if authorization_confirmed is not True:raise PermissionError('Explicit source authorization is required')
    if len(records)>500:raise ValueError('Maximum batch size is 500')
    offers=[];errors=[]
    for i,r in enumerate(records):
        try:offers.append(AuthorizedOffer.model_validate(r))
        except Exception:errors.append({'record_index':i,'reason':'invalid or unsupported offer'})
    # Reject ambiguous duplicate IDs in one batch, rather than silently choosing one.
    identities={}
    for o in offers:
        k=(o.retailer,o.external_id)
        if k not in identities:identities[k]=o
        elif o!=identities[k]:identities[k]=None
    conflicting=sum(o is None for o in identities.values())
    accepted=0;stale=0
    with master.transaction() as c:
        for o in identities.values():
            if o is None:continue
            if o.canonical_product_id:
                row=master.q(c, 'SELECT p.payload,cat.name,b.name FROM product_classifications pc JOIN products p ON p.id=pc.product_id JOIN categories cat ON cat.id=pc.category_id LEFT JOIN brands b ON b.id=pc.brand_id WHERE p.id=?',(o.canonical_product_id,)).fetchone()
                if not row:
                    errors.append({'external_id':o.external_id,'reason':'canonical product not recorded'});continue
                p=json.loads(row[0]); existing=retailer_link(p.get('product_url'))
                # No fuzzy matching guesses: exact retailer SKU URL (ignoring query tracking) plus category.
                if row[1]!=o.category or (o.brand and row[2] and master.norm(o.brand)!=master.norm(row[2])) or not existing or existing[0]!=o.retailer or existing[1].split('?')[0].rstrip('/')!=o.product_url.split('?')[0].rstrip('/'):
                    errors.append({'external_id':o.external_id,'reason':'canonical identity not verified by exact recorded product URL/category/brand'});continue
            observed=o.observed_at.astimezone(timezone.utc).isoformat()
            old=master.q(c,'SELECT observed_at FROM retailer_offers_v4 WHERE retailer=? AND external_id=?',(o.retailer,o.external_id)).fetchone()
            if old and old[0]>observed:stale+=1;continue
            master.q(c,'INSERT INTO retailer_offers_v4 (retailer,external_id,canonical_product_id,title,category,brand,model,variant,price,original_price,currency,product_url,available,specifications,observed_at,authorization_ref) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(retailer,external_id) DO UPDATE SET canonical_product_id=excluded.canonical_product_id,title=excluded.title,category=excluded.category,brand=excluded.brand,model=excluded.model,variant=excluded.variant,price=excluded.price,original_price=excluded.original_price,currency=excluded.currency,product_url=excluded.product_url,available=excluded.available,specifications=excluded.specifications,observed_at=excluded.observed_at,authorization_ref=excluded.authorization_ref WHERE retailer_offers_v4.observed_at<=excluded.observed_at',(o.retailer,o.external_id,o.canonical_product_id,o.title,o.category,o.brand,o.model,o.variant,o.price,o.original_price,o.currency,o.product_url,o.available,master.j(o.specifications),observed,o.authorization_ref))
            if o.price is not None:master.q(c,'INSERT INTO retailer_prices_v4 VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',(o.retailer,o.external_id,observed,o.price,o.currency))
            accepted+=1
    # Staged offers feed ranking evidence; with long catalog cache
    # TTLs an ingest must invalidate like every other catalog write.
    master.clear_cache()
    return {'accepted':accepted,'stale_ignored':stale,'conflicting_ids':conflicting,'rejected':errors,'distinct_feed_ids':len(identities),'status':'staged only; not a live catalog integration'}
