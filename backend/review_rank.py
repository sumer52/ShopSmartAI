"""Authorized, bounded individual-review ingestion and precomputed ranking evidence.

Contract-authorized retailer reviews are never used as an LLM prompt or displayed
verbatim. The exact retailer product and review IDs are required; no fuzzy attachment.
Ranking only discounts confidence in recorded ratings and never changes hard filters.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from backend import master, retailer, review_intelligence
from backend.evidence_policy import access, local_research
from backend.purchase import retailer_link

MAX_ANALYZED=500
MIN_SAMPLE=5
MAX_DISCOUNT=.35

class AuthorizedReview(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    retailer:Literal['Flipkart','Amazon India']
    external_id:str=Field(min_length=1,max_length=150)
    external_review_id:str=Field(min_length=1,max_length=150)
    canonical_product_id:str=Field(min_length=1,max_length=150)
    review_text:str=Field(min_length=1,max_length=4000)
    source_url:str=Field(max_length=2000)
    authorization_ref:str=Field(min_length=8,max_length=300)
    rating:float|None=Field(default=None,ge=1,le=5,allow_inf_nan=False)
    reviewed_at:datetime|None=None
    verified_purchase:bool|None=None
    @model_validator(mode='after')
    def verify(self):
        link=retailer_link(self.source_url)
        if not link or link[0]!=self.retailer:raise ValueError('Invalid source retailer product URL')
        if self.reviewed_at and (self.reviewed_at.tzinfo is None or self.reviewed_at>datetime.now(timezone.utc)):raise ValueError('Invalid reviewed_at time')
        return self

def init_storage():
    retailer.init_storage()
    with master.transaction() as c:
        for sql in Path(__file__).with_name('migrations').joinpath('v45_review_rank.sql').read_text().split(';'):
            if sql.strip():c.execute(sql)

def ready(c):
    if __import__('os').getenv('DATABASE_URL'):
        return bool(master.q(c,"SELECT to_regclass('public.review_rank_summary_v45') IS NOT NULL").fetchone()[0])
    return bool(master.q(c,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_rank_summary_v45'").fetchone())

def summarize(c,pid):
    # Contract-authorized rows are stored separately from open-license research evidence.
    raw=master.q(c,'SELECT retailer,external_id,external_review_id,review_text,source_url,rating,reviewed_at,verified_purchase FROM retailer_reviews_v45 WHERE canonical_product_id=? ORDER BY retailer,external_id,external_review_id LIMIT ?', (pid,MAX_ANALYZED)).fetchall()
    rows=[];meta={}
    for vendor,sku,rid,text,url,rating,stamp,verified in raw:
        key=vendor+':'+sku+':'+rid
        rows.append((key,text,url));meta[key]={'rating':rating,'reviewed_at':stamp,'verified_purchase':verified}
    # Existing licensed reviews can contribute only when their license allows normal access.
    # Noncommercial/research opt-in does not create production ranking evidence.
    if not local_research() and len(rows)<MAX_ANALYZED:
        licenses=[x[0] for x in master.q(c,'SELECT DISTINCT license FROM evidence_reviews WHERE product_id=?',(pid,)).fetchall() if access(x[0])]
        if licenses:
            rest=master.q(c,'SELECT id,review_text,source_url FROM evidence_reviews WHERE product_id=? AND license IN ('+','.join('?' for _ in licenses)+') ORDER BY id LIMIT ?',(pid,*licenses,MAX_ANALYZED-len(rows))).fetchall()
            rows.extend(rest)
    analysis=review_intelligence.analyze(rows,metadata=meta)
    # Remove individual textual excerpts entirely. Audit consists of IDs and cue labels.
    discount_eligible={'duplicate text','near-identical text','incentive disclosure'}
    suspicious=sum(bool(discount_eligible.intersection(a['reasons'])) for a in analysis['audit'])
    analysis['ranking_discount_eligible_reviews']=suspicious
    analysis['ranking_discount_policy']='Only sufficiently specific duplicated text or explicit incentive cues reduce rating confidence; generic short repeats and promotional words alone do not.'
    master.q(c,'INSERT INTO review_rank_summary_v45 VALUES (?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET analyzed_count=excluded.analyzed_count,suspicious_count=excluded.suspicious_count,method=excluded.method,summary_json=excluded.summary_json,updated_at=excluded.updated_at',(pid,len(rows),suspicious,analysis['method'],master.j(analysis),master.now()))
    return analysis

def ingest(records,*,authorization_confirmed=False):
    if authorization_confirmed is not True:raise PermissionError('Explicit authorization for individual review use is required')
    if len(records)>500:raise ValueError('Maximum batch size is 500')
    rejected=[];accepted=0;duplicates=0;ids=set()
    with master.transaction() as c:
        if not ready(c):raise RuntimeError('Apply the V4.5 owner migration first')
        for i,record in enumerate(records):
            try:x=AuthorizedReview.model_validate(record)
            except Exception:rejected.append({'record_index':i,'reason':'invalid review metadata'});continue
            o=master.q(c,'SELECT canonical_product_id, product_url FROM retailer_offers_v4 WHERE retailer=? AND external_id=?',(x.retailer,x.external_id)).fetchone()
            if not o or o[0]!=x.canonical_product_id or o[1].split('?')[0].rstrip('/')!=x.source_url.split('?')[0].rstrip('/'):
                rejected.append({'record_index':i,'reason':'offer, canonical ID or source URL mismatch'});continue
            stamp=x.reviewed_at.astimezone(timezone.utc).isoformat() if x.reviewed_at else None
            old=master.q(c,'SELECT canonical_product_id,review_text,source_url,authorization_ref,rating,reviewed_at,verified_purchase FROM retailer_reviews_v45 WHERE retailer=? AND external_id=? AND external_review_id=?',(x.retailer,x.external_id,x.external_review_id)).fetchone()
            actual=(x.canonical_product_id,x.review_text,x.source_url,x.authorization_ref,x.rating,stamp,x.verified_purchase)
            if old:
                if tuple(old)==actual:duplicates+=1
                else:rejected.append({'record_index':i,'reason':'conflicting immutable review ID'})
                continue
            master.q(c,'INSERT INTO retailer_reviews_v45 VALUES (?,?,?,?,?,?,?,?,?,?,?)',(x.retailer,x.external_id,x.external_review_id,*actual,master.now()))
            accepted+=1;ids.add(x.canonical_product_id)
        for pid in sorted(ids):summarize(c,pid)
    master.clear_cache();clear_evidence_cache()
    return {'accepted':accepted,'duplicates':duplicates,'rejected':rejected,'summaries_updated':len(ids)}

def refresh(pid):
    with master.transaction() as c:
        if not ready(c):raise RuntimeError('Apply the V4.5 owner migration first')
        result=summarize(c,pid)
    master.clear_cache();clear_evidence_cache()
    return result

def read_summary(pid):
    import json
    with master.transaction(readonly=True) as c:
        if not ready(c):return None
        r=master.q(c,'SELECT summary_json,updated_at FROM review_rank_summary_v45 WHERE product_id=?',(pid,)).fetchone()
    if not r:return None
    result=json.loads(r[0]);result.pop('audit',None)
    return {**result,'updated_at':r[1]}

_evidence_cache={}
def clear_evidence_cache():
    _evidence_cache.clear()
def ranking_evidence(f):
    # TTL-cached per scope (900s, matching the rank cache): recommend
    # called this join on every cold rank even with zero authorized
    # reviews stored. ingest()/refresh() clear it with clear_cache().
    if local_research():return {}
    import time as _time
    key=(master._db_key(),master.j(master._canonical_scope(
        {k:v for k,v in (f or {}).items() if k not in ('priorities','sort')})))
    hit=_evidence_cache.get(key)
    if hit and _time.monotonic()-hit[0]<900:return dict(hit[1])
    with master.transaction(readonly=True) as c:
        if not ready(c):return {}
        w,args=master.where(f)
        rows=master.q(c,'SELECT r.product_id,r.analyzed_count,r.suspicious_count,r.method'+master.BASE+' JOIN review_rank_summary_v45 r ON r.product_id=p.id'+w,args).fetchall()
    result={pid:{'analyzed':n,'suspicious':s,'method':method} for pid,n,s,method in rows if n>=MIN_SAMPLE and 0<=s<=n and method==review_intelligence.VERSION}
    if len(_evidence_cache)>=64:_evidence_cache.clear()
    _evidence_cache[key]=(_time.monotonic(),result)
    return dict(result)

def rating_multiplier(evidence):
    if not evidence or evidence['analyzed']<MIN_SAMPLE:return 1.0
    # Shrink small samples; cap rating discount, never label a product counterfeit.
    n=evidence['analyzed'];s=evidence['suspicious']
    return 1-min(MAX_DISCOUNT,(s/n)*(n/(n+10))*.5)

def status():
    """Aggregated counts only: no review IDs, content or contracts."""
    with master.transaction(readonly=True) as c:
        if not ready(c):return {'status':'not configured','products_with_summaries':0,'reviews_analyzed':0}
        n,total=master.q(c,'SELECT COUNT(*),COALESCE(SUM(analyzed_count),0) FROM review_rank_summary_v45').fetchone()
        return {'status':'available' if total else 'no authorized product-matched reviews','products_with_summaries':int(n),'reviews_analyzed':int(total),'method':review_intelligence.VERSION}
