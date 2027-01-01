"""Build a read-only, locally trained semantic vector index from the six retained sources.
No network downloads, no raw reviews, no production writes, no pickle.
"""
import argparse,json,os
from pathlib import Path
from backend import master,semantic

def build(path,dimensions=64):
    if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE'):raise ValueError('Use explicit local SQLite catalog, not PostgreSQL')
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize
    approved={x['dataset'] for x in json.loads((master.ROOT/'catalog'/'sources.json').read_text())}
    with master.transaction() as c:
        rows=master.q(c,master.SELECT+master.BASE+' ORDER BY p.id').fetchall()
    products=[p for p in map(master.record,rows) if p['dataset'] in approved]
    if len(products)<3:raise ValueError('At least three source records required')
    docs=[semantic.document(p) for p in products]
    tf=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=18000,sublinear_tf=True,dtype=np.float32)
    X=tf.fit_transform(docs)
    k=min(dimensions,X.shape[0]-1,X.shape[1]-1)
    if k<2:raise ValueError('Insufficient catalog vocabulary')
    svd=TruncatedSVD(n_components=k,n_iter=5,random_state=42)
    vectors=normalize(svd.fit_transform(X)).astype(np.float32)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:np.savez_compressed(f,model=np.array(semantic.MODEL),ids=np.array([p['id'] for p in products]),doc_hashes=np.array([semantic.digest(p) for p in products]),terms=tf.get_feature_names_out().astype(str),idf=tf.idf_.astype(np.float32),components=svd.components_.astype(np.float32),vectors=vectors)
    return {'model':semantic.MODEL,'products':len(products),'source_datasets':sorted(approved),'dimensions':k,'terms':X.shape[1],'bytes':path.stat().st_size,'explained_variance_ratio':round(float(svd.explained_variance_ratio_.sum()),5)}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--dimensions',type=int,default=64);a=p.parse_args()
    print(json.dumps(build(a.output,max(2,min(128,a.dimensions))),indent=2))
