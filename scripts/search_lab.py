"""Explicit local-only experiments, not a production dependency.
Uses locally installed Sentence Transformers and FAISS to compare semantic
retrieval against the existing catalog. No model auto-download or database writes.
"""
import argparse, json
from pathlib import Path

def semantic(model_path, catalog, query, category):
    import numpy as np
    import faiss
    from sentence_transformers import SentenceTransformer
    from langchain_core.documents import Document
    model_path=Path(model_path)
    if not model_path.is_dir():raise ValueError('Provide an existing local embedding model directory')
    rows=[]
    with Path(catalog).open(encoding='utf8') as stream:
        for line in stream:
            row=json.loads(line)
            if not category or row['category']==category:rows.append(row)
    if not rows:return []
    documents=[Document(page_content=r['name']+' '+r['category']+' '+ ' '.join(map(str,r['specs'].values())),metadata={'id':r['id']}) for r in rows]
    encoder=SentenceTransformer(str(model_path),local_files_only=True)
    matrix=np.asarray(encoder.encode([d.page_content for d in documents],normalize_embeddings=True,batch_size=32),dtype='float32')
    index=faiss.IndexFlatIP(matrix.shape[1]);index.add(matrix)
    vector=np.asarray(encoder.encode([query],normalize_embeddings=True),dtype='float32')
    scores,positions=index.search(vector,min(10,len(rows)))
    return [{'id':rows[i]['id'],'name':rows[i]['name'],'recorded_price':rows[i]['price'],'similarity':float(score)} for i,score in zip(positions[0],scores[0]) if i>=0]

def meili(catalog,url,key):
    """Index an explicitly provided local test service, never production by default."""
    from urllib.parse import urlparse
    import meilisearch
    endpoint=urlparse(url)
    if endpoint.hostname not in ('localhost','127.0.0.1','::1'):raise ValueError('Only a local test Meilisearch URL is accepted')
    client=meilisearch.Client(url,key)
    index=client.index('shopsmart_lab')
    batch=[]
    with Path(catalog).open(encoding='utf8') as stream:
        for line in stream:
            row=json.loads(line)
            batch.append({k:row[k] for k in ('id','name','brand','price','category','currency')})
            if len(batch)>=1000:index.add_documents(batch,primary_key='id');batch=[]
    if batch:index.add_documents(batch,primary_key='id')
    print('Index tasks submitted to local Meilisearch. Wait for successful indexing before querying.')
if __name__=='__main__':
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('semantic');a.add_argument('--model',required=True);a.add_argument('--catalog',required=True);a.add_argument('--query',required=True);a.add_argument('--category')
    b=sub.add_parser('meili');b.add_argument('--catalog',required=True);b.add_argument('--url',default='http://127.0.0.1:7700')
    args=parser.parse_args()
    if args.mode=='semantic':print(json.dumps(semantic(args.model,args.catalog,args.query,args.category),indent=2))
    else:
        import os
        meili(args.catalog,args.url,os.getenv('MEILI_LAB_KEY',''))
