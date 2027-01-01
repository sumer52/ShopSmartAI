"""Guarded Neon HTTP SQL migration when direct PostgreSQL is unavailable.

Reconcile a verified, isolated V1.6 normalization with an identical V1.5
catalog. Do not use across arbitrary databases. Run --prepare with secure
SOURCE_DATABASE_URL / TARGET_DATABASE_URL; rehearse --apply on a fresh
backup clone before any production apply. The plan contains catalog facts
only, no credentials or personal/session data. Atomic application verifies
pre- and post-fingerprints; a mismatch rolls back all changes.
"""
import argparse, concurrent.futures, datetime, hashlib, json, os, subprocess, uuid
from pathlib import Path
from urllib.parse import urlsplit

REFS={'departments':'id','categories':'id','subcategories':'id','brands':'id','attribute_definitions':'id','category_attributes':'category_id,attribute_id'}
DIFFS={'product_classifications':'product_id','product_attribute_values':'product_id,attribute_id,value_key','classification_review_queue':'product_id'}
STATIC={'products':'id','datasets':'id','product_offers':'product_id','product_sources':'product_id,dataset_id','product_reviews':'product_id','product_images':'product_id,url','product_variants':'id'}
KEYS={**REFS,**DIFFS,**STATIC}
COLS=['product_id','category_id','subcategory_id','product_type','product_type_key','brand_id','brand_evidence','fingerprint','attributes_json','metadata_json']

def run(uri,query=None,params=None,queries=None):
    if urlsplit(uri).scheme not in ('postgres','postgresql'):raise ValueError('Expected Postgres URL')
    host=urlsplit(uri).hostname
    if not host.endswith('.neon.tech'):raise ValueError('Expected Neon endpoint')
    data={'query':query,'params':params or []} if queries is None else {'queries':[{'query':a,'params':b} for a,b in queries]}
    p=subprocess.run(['curl','--silent','--show-error','--fail-with-body','--max-time','180','-X','POST','https://'+host+'/sql','-H','Content-Type: application/json','-H','Neon-Connection-String: '+uri,'-H','Neon-Batch-Isolation-Level: Serializable','--data-binary','@-'],input=json.dumps(data,ensure_ascii=False).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode:
        # No potentially sensitive request or returned record written to logs.
        try: d=json.loads(p.stdout);code=d.get('code') or d.get('error') or 'SQL failure'
        except ValueError:code='HTTPS error'
        raise RuntimeError(str(code)[:100])
    return json.loads(p.stdout)

def rowhash(table):
    return "payload" if table=='products' else "(to_jsonb(t)-'imported_at')::text" if table=='datasets' else "row_to_json(t)::text"
def stat_sql(t):
    return "SELECT count(*)::text AS n,coalesce(md5(string_agg(md5("+rowhash(t)+"),'' ORDER BY "+KEYS[t]+")),'empty') AS h FROM "+t+" t"
def stats(uri):
    sql=' UNION ALL '.join("SELECT '"+t+"' AS table_name,s.* FROM ("+stat_sql(t)+") s" for t in KEYS)
    return {r.pop('table_name'):r for r in run(uri,sql)['rows']}
def hashes(uri,t):
    if t=='product_attribute_values':
        sql="SELECT product_id,md5(string_agg(md5(row_to_json(t)::text),'' ORDER BY attribute_id,value_key)) AS h FROM "+t+" t GROUP BY product_id"
    else:sql="SELECT product_id,md5(row_to_json(t)::text) AS h FROM "+t+" t"
    return {r['product_id']:r['h'] for r in run(uri,sql)['rows']}
def rows(uri,t,ids=None):
    sql="SELECT row_to_json(t)::text AS payload FROM "+t+" t"
    ps=[]
    if ids is not None:
        if not ids:return []
        sql+=" WHERE product_id IN (SELECT jsonb_array_elements_text($1::jsonb))";ps=[json.dumps(ids)]
    return [json.loads(r['payload']) for r in run(uri,sql,ps)['rows']]
def versions(uri):return [r['version'] for r in run(uri,'SELECT version FROM master_schema_version ORDER BY version')['rows']]
def table_assert(t,expected):
    return ('SELECT 1 / CASE WHEN n=$1 AND h=$2 THEN 1 ELSE 0 END FROM ('+stat_sql(t)+') q',[expected['n'],expected['h']])
def prepare(source,target,plan_path):
    if urlsplit(source).hostname==urlsplit(target).hostname:raise ValueError('Source and target must be isolated')
    if versions(source)!=['1.5','1.6'] or versions(target)!=['1.5']:raise ValueError('Unexpected source/target versions')
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        a,b=ex.map(stats,[target,source])
    for t in STATIC:
        if a[t]!=b[t]:raise RuntimeError('Non-normalized data differs: '+t)
    delta={};changed={}
    for t,keys in REFS.items():
        old=rows(target,t);new=rows(source,t);cols=keys.split(',')
        idx=lambda r:tuple(r[c] for c in cols)
        prev={idx(r):r for r in old};after={idx(r):r for r in new}
        if any(after.get(k)!=v for k,v in prev.items()):raise RuntimeError('Reference change is not additive: '+t)
        delta[t]=[v for k,v in after.items() if k not in prev]
    for t in DIFFS:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            old,new=ex.map(lambda u:hashes(u,t),[target,source])
        ids=sorted(i for i in old.keys()|new.keys() if old.get(i)!=new.get(i))
        if t=='product_classifications' and old.keys()!=new.keys():raise RuntimeError('Classification IDs differ')
        if t=='classification_review_queue':
            for u in (source,target):
                if run(u,"SELECT count(*)::text AS n FROM classification_review_queue WHERE status<>'pending'")['rows'][0]['n']!='0':raise RuntimeError('Manual review states exist')
        changed[t]=ids;delta[t]=[]
        for i in range(0,len(ids),500):delta[t].extend(rows(source,t,ids[i:i+500]))
    summary={'versions':{'source':versions(source),'target':versions(target)},'before':a,'after':b,'changed_products':{t:len(ids) for t,ids in changed.items()},'rows_in_delta':{t:len(rs) for t,rs in delta.items()}}
    plan={'report':summary,'delta':delta,'changed':changed}
    Path(plan_path).write_text(json.dumps(plan,ensure_ascii=False))
    print(json.dumps({k:v for k,v in summary.items() if k not in ('before','after')},indent=2),flush=True)

def apply(target,path):
    plan=json.loads(Path(path).read_text());a=plan['report']['before'];b=plan['report']['after'];d=plan['delta'];changed=plan['changed']
    if versions(target)!=['1.5'] or stats(target)!=a:raise RuntimeError('Target checksum or version mismatch, no write')
    qs=[("SET LOCAL lock_timeout='5s'",[]),("SET LOCAL statement_timeout='120s'",[]),("LOCK TABLE "+','.join(KEYS)+",master_schema_version IN SHARE ROW EXCLUSIVE MODE NOWAIT",[]),("SELECT 1 / CASE WHEN array_agg(version ORDER BY version)=ARRAY['1.5']::text[] THEN 1 ELSE 0 END FROM master_schema_version",[])]
    qs.extend(table_assert(t,a[t]) for t in KEYS)
    for t in REFS:
        if d[t]:qs.append(("INSERT INTO "+t+" SELECT * FROM jsonb_populate_recordset(NULL::"+t+",$1::jsonb) ON CONFLICT DO NOTHING",[json.dumps(d[t],ensure_ascii=False)]))
    t='product_classifications'
    for i in range(0,len(d[t]),250):
        qs.append(("INSERT INTO "+t+" SELECT * FROM jsonb_populate_recordset(NULL::"+t+",$1::jsonb) ON CONFLICT(product_id) DO UPDATE SET "+','.join(c+'=excluded.'+c for c in COLS[1:]),[json.dumps(d[t][i:i+250],ensure_ascii=False)]))
    for t in ('product_attribute_values','classification_review_queue'):
        if not changed[t]:continue
        qs.append(("DELETE FROM "+t+" WHERE product_id IN (SELECT jsonb_array_elements_text($1::jsonb))",[json.dumps(changed[t])]))
        for i in range(0,len(d[t]),1000):
            qs.append(("INSERT INTO "+t+" SELECT * FROM jsonb_populate_recordset(NULL::"+t+",$1::jsonb)",[json.dumps(d[t][i:i+1000],ensure_ascii=False)]))
    qs.extend(table_assert(t,b[t]) for t in KEYS)
    qs.append(("INSERT INTO master_schema_version(version,migrated_at) VALUES ('1.6',$1)",[datetime.datetime.now(datetime.timezone.utc).isoformat()]))
    qs.append(("INSERT INTO import_logs SELECT md5($1||dataset_id),dataset_id,$2,count(*),0,'success','Verified V1.6 normalized catalog delta; original product payloads retained.' FROM product_sources GROUP BY dataset_id",[str(uuid.uuid4()),datetime.datetime.now(datetime.timezone.utc).isoformat()]))
    size=len(json.dumps({'queries':qs},ensure_ascii=False).encode())
    if size>30_000_000:raise RuntimeError('Delta exceeds conservative atomic transfer limit')
    print('Atomic transaction bytes:',size,'statements:',len(qs),flush=True)
    result=run(target,queries=qs)
    if 'results' not in result:raise RuntimeError('Unexpected batch response')
    if versions(target)!=['1.5','1.6'] or stats(target)!=b:raise RuntimeError('Post-commit verification failed')
    print('Verified V1.6 catalog: all',len(KEYS),'normalized and static table fingerprints match source; legacy product payloads unchanged.',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','apply']);p.add_argument('plan');p.add_argument('--confirm-owner-migration',action='store_true');args=p.parse_args()
    if args.mode=='prepare':prepare(os.environ['SOURCE_DATABASE_URL'],os.environ['TARGET_DATABASE_URL'],args.plan)
    else:
        if not args.confirm_owner_migration:p.error('Expected explicit owner migration consent')
        apply(os.environ['TARGET_DATABASE_URL'],args.plan)
