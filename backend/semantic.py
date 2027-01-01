"""Opt-in catalog-trained latent semantic retrieval (TF-IDF + truncated SVD).
This is not a pretrained language model. Never replace mandatory SQL filters.
Only an operator-created local index is read; no pickled objects or downloads.
"""
import hashlib,json,math,os,re,threading
from collections import Counter
from pathlib import Path
from backend import master

MODEL='catalog-lsa-v1'
_lock=threading.Lock()
_cached=None
TOKEN=re.compile(r'(?u)\b\w\w+\b')

def document(p):
    return ' '.join([p['name'],p.get('brand') or '',p['category'],p.get('product_type') or '',*[str(a['value']) for a in p.get('attributes',{}).values()]])

def digest(p):return hashlib.sha256(document(p).encode()).hexdigest()

def enabled():
    path=os.getenv('SHOPSMART_SEMANTIC_INDEX','')
    return bool(path and Path(path).is_file())

def load_index():
    global _cached
    if not enabled():return None
    import numpy as np
    path=Path(os.environ['SHOPSMART_SEMANTIC_INDEX']).resolve()
    stat=path.stat();key=(str(path),stat.st_mtime_ns,stat.st_size)
    if stat.st_size>160_000_000:raise ValueError('Semantic index too large')
    with _lock:
        if _cached and _cached[0]==key:return _cached[1]
        with np.load(path,allow_pickle=False) as bundle:
            data={k:bundle[k] for k in ('ids','doc_hashes','terms','idf','components','vectors','model')}
        n,v=len(data['ids']),len(data['terms'])
        if str(data['model'].item())!=MODEL or not 1<=n<=150000 or not 1<=v<=25000 or data['vectors'].ndim!=2 or data['vectors'].shape[0]!=n or data['vectors'].shape[1]>128 or data['components'].shape!=(data['vectors'].shape[1],v) or data['idf'].shape!=(v,) or data['doc_hashes'].shape!=(n,):raise ValueError('Invalid semantic index dimensions')
        if not all(np.isfinite(data[k]).all() for k in ('vectors','components','idf')):raise ValueError('Invalid semantic index values')
        if len(set(data['ids'].tolist()))!=n or len(set(data['terms'].tolist()))!=v:raise ValueError('Duplicate index entries')
        data['vocab']={t:i for i,t in enumerate(data['terms'].tolist())}
        _cached=(key,data)
        return data

def search(query,criteria,limit=5):
    # Numeric constraints and named variants belong in exact search or structured fields.
    if re.search(r'\d',query):raise ValueError('Use exact catalog search for model numbers; put budgets and numeric specifications in filters.')
    if not criteria.get('category'):raise ValueError('Choose a category for meaning-based search.')
    index=load_index()
    if index is None:
        # Low-resource fallback only for an explicit supported device-use concept.
        # It is not an embedding score and never weakens mandatory filters.
        from backend.meaning import use_case
        case=use_case(query)
        if case and criteria.get('category') in ('Smartphones','Laptops'):
            products,count=master.recommend(criteria,[case],limit=max(limit,10))
            keys=master.USE_CASE_FEATURES.get(case,{})
            items=[p for p in products if any(p.get('attributes',{}).get(k,{}).get('number') is not None for k in keys)][:limit]
            return {'status':'available','model':'documented-concept-v1','items':items,'total':len(items),'message':'Meaning-based use-case mapping and documented specification weighting; not an embedding similarity or performance benchmark. Historical prices.','use_case':case,'matching_catalog_count':count}
        return {'status':'blocked','model':MODEL,'items':[],'total':0,'message':'Meaning-based index is not configured. Try a supported device use case or exact catalog search.'}
    import numpy as np
    words=TOKEN.findall(query.lower())
    terms=words+[' '.join(words[i:i+2]) for i in range(len(words)-1)]
    freq=Counter(t for t in terms if t in index['vocab'])
    if not freq:return {'status':'available','model':MODEL,'items':[],'total':0,'message':'No indexed terms match. Try a more specific description.'}
    vec=np.zeros(len(index['terms']),dtype=np.float32)
    for t,n in freq.items():
        i=index['vocab'][t];vec[i]=(1+math.log(n))*index['idf'][i]
    vec/=max(float(np.linalg.norm(vec)),1e-9)
    query_vector=index['components']@vec
    norm=float(np.linalg.norm(query_vector))
    if norm<=1e-9:return {'status':'available','model':MODEL,'items':[],'total':0,'message':'No meaningful vector match.'}
    query_vector/=norm
    # SQL enforces all mandatory constraints, then only eligible IDs enter vector ranking.
    w,args=master.where(criteria)
    with master.transaction(readonly=True) as c:
        allowed={str(r[0]) for r in master.q(c,'SELECT p.id'+master.BASE+w,args).fetchall()}
    positions=np.flatnonzero(np.isin(index['ids'],list(allowed)))
    if not len(positions):return {'status':'available','model':MODEL,'items':[],'total':0,'message':'No products match your mandatory filters.'}
    scores=index['vectors'][positions]@query_vector
    # Retrieving exact rows again enforces name matcher, rejects stale documents.
    order=positions[np.argsort(-scores,kind='stable')]
    by_score={int(i):float(s) for i,s in zip(positions,scores)}
    items=[];seen=set()
    for offset in range(0,len(order),100):
        batch=[int(i) for i in order[offset:offset+100] if by_score[int(i)]>=.15]
        if not batch:break
        rows={p['id']:p for p in master.all_matches(criteria,[str(index['ids'][i]) for i in batch],include_evidence=False)}
        for i in batch:
            p=rows.get(str(index['ids'][i]))
            if not p or digest(p)!=str(index['doc_hashes'][i]) or p['fingerprint'] in seen:continue
            p['semantic_similarity']=round(by_score[i],4);seen.add(p['fingerprint']);items.append(p)
            if len(items)>=limit:break
        if len(items)>=limit:break
    from backend.evidence import attach_images
    return {'status':'available','model':MODEL,'items':attach_images(items),'total':len(items),'eligible_indexed_records':len(positions),'message':'Catalog-trained latent semantic similarity; not a verified suitability score. Historical prices. Exact models use strict catalog search.'}
