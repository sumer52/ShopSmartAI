"""Read-only validation on recovered, private SQLite staging archive.
Never export review text, externally linked images, credentials or personal data.
"""
import json,os,time
from pathlib import Path
from backend import evidence,master,semantic
from backend.catalog import transaction
from unittest.mock import patch
if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE') or not semantic.enabled():raise SystemExit('Select isolated SQLite archive and locally built index')
queries=[
 ('comfortable walking shoes','Footwear',2500,'Puma'),('running training shoes','Footwear',2000,None),('formal office shoes','Footwear',2000,None),
 ('cotton casual summer clothing','Clothing',1000,None),('wedding dress embroidery','Clothing',2500,None),('warm winter jacket','Clothing',3000,None),
 ('laptop programming memory','Laptops',60000,None),('portable college laptop','Laptops',45000,None),('gaming graphics laptop','Laptops',90000,None),
 ('phone camera photography','Smartphones',30000,'Samsung'),('smartphone battery charging','Smartphones',20000,None),('wireless earbuds music','Headphones',2500,None),
 ('noise cancellation headphones','Headphones',5000,None),('television streaming display','Televisions',40000,None),('washing machine laundry','Appliances',25000,None),
 ('refrigerator cooling kitchen','Appliances',30000,None),('wooden desk office','Furniture',15000,None),('sofa living room','Furniture',20000,None),
 ('hair shampoo','Beauty & Personal Care',1000,None),('face skincare cream','Beauty & Personal Care',1000,None),('coffee breakfast','Groceries',1000,None),
 ('rice cooking','Groceries',1500,None),('fitness tracking smartwatch','Smartwatches',5000,None),('analog wristwatch','Watches',3000,None),
 ('computer keyboard typing','Computer Accessories',2000,None),('portable phone charger','Computer Accessories',2000,None),
 ('kitchen cookware utensils','Home & Kitchen',2500,None),('school notebook stationery','Books & Stationery',1000,None),
 ('dog food nutrition','Pet Supplies',1500,None),('football training','Sports & Fitness',2000,None)]
rows=[];errors=[]
with transaction() as c:
    review_ids=[r[0] for r in c.execute('SELECT DISTINCT product_id FROM evidence_review_bundles ORDER BY product_id').fetchall()]
    image_ids=[r[0] for r in c.execute('SELECT DISTINCT product_id FROM evidence_image_links ORDER BY product_id').fetchall()]
    queue=c.execute('SELECT reason,COUNT(*) FROM classification_review_queue GROUP BY reason ORDER BY COUNT(*) DESC').fetchall()
    source_counts=c.execute('SELECT dataset_id,COUNT(*) FROM product_sources GROUP BY dataset_id ORDER BY dataset_id').fetchall()
    suspect_ram=c.execute("SELECT COUNT(*) FROM product_attribute_values av JOIN classification_review_queue q ON q.product_id=av.product_id WHERE av.attribute_id='ram_gb' AND q.reason LIKE '%Title RAM conflicts%'").fetchone()[0]
    bad_screen=c.execute("SELECT COUNT(*) FROM product_attribute_values WHERE attribute_id='screen_inches' AND numeric_value<1").fetchone()[0]
    bad_refresh=c.execute("SELECT COUNT(*) FROM product_attribute_values WHERE attribute_id='refresh_rate_hz' AND numeric_value<20").fetchone()[0]
with patch.dict(os.environ,{'SHOPSMART_LOCAL_RESEARCH_EVIDENCE':'false'}):
    public_counts=evidence.counts()
    for pid in review_ids:
        r=evidence.reviews(pid)
        if r['status']!='blocked' or r.get('aggregate_review_evidence'):errors.append({'test':'restricted_review_exposure','id':pid})
    for start in range(0,len(image_ids),100):
        for p in master.all_matches({},image_ids[start:start+100]):
            if p['images']:errors.append({'test':'restricted_image_exposure','id':p['id']})
with patch.dict(os.environ,{'SHOPSMART_LOCAL_RESEARCH_EVIDENCE':'true'}):
    local_counts=evidence.counts();review_pass=0
    for pid in review_ids:
        r=evidence.reviews(pid)
        if r['status']=='available' and r.get('aggregate_review_evidence',{}).get('source_bundle_count',0)>0 and r['imported_review_count']==0 and r['analyzed_review_count']==0 and r['summary']==[]:review_pass+=1
        else:errors.append({'test':'local_review_boundary','id':pid})
    linked=0
    for start in range(0,len(image_ids),100):
        linked+=sum(bool(p['image_evidence']) for p in master.all_matches({},image_ids[start:start+100]))
with patch.dict(os.environ,{'SHOPSMART_LOCAL_RESEARCH_EVIDENCE':'false'}):
    for query,category,budget,brand in queries:
        f={'category':category,'currency':'INR','max_price':budget,**({'brand':brand} if brand else {})}
        t=time.perf_counter();d=semantic.search(query,f);elapsed=round(1000*(time.perf_counter()-t),2)
        result=[]
        for p in d['items']:
            s=master.get_product(p['id'])
            if not s or s['price']!=p['price'] or s['category']!=category or p['price']>budget or p['currency']!='INR' or (brand and p['brand']!=brand):errors.append({'test':'semantic_constraint','query':query,'id':p['id']})
            result.append({'id':p['id'],'name':p['name'],'brand':p['brand'],'price':p['price'],'score':p['semantic_similarity']})
        rows.append({'query':query,'criteria':f,'results':result,'elapsed_ms':elapsed})
    assert not semantic.search('running shoes',{'category':'Footwear','currency':'INR','max_price':1})['items']
summary={'environment':'recovered noncommercial local SQLite archive; only six retained core sources included in meaning index; no review text exported','source_counts':dict(source_counts),'total_products':sum(n for _,n in source_counts),'review_products':len(review_ids),'local_review_products_verified':review_pass,'restricted_links_product_count':len(image_ids),'local_image_link_products':linked,'default_eligible_evidence_counts':public_counts,'local_research_evidence_counts':local_counts,'classification_queue':dict(queue),'potential_ram_conflicts_remaining_in_normalized_values':suspect_ram,'invalid_screen_values':bad_screen,'invalid_refresh_values':bad_refresh,'semantic_cases':len(rows),'semantic_nonempty':sum(bool(r['results']) for r in rows),'semantic_result_count':sum(len(r['results']) for r in rows),'semantic_p95_ms':sorted(r['elapsed_ms'] for r in rows)[int(.95*(len(rows)-1))],'errors':errors,'semantic_queries':rows,'limitations':'Constraint and identity evaluation, not human relevance judgments, not production performance. No external image URL fetch or live price checks.'}
path=Path('artifacts/test-results/v32-actual-audit.json');path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(summary,indent=2,ensure_ascii=False))
print(json.dumps({k:v for k,v in summary.items() if k!='semantic_queries'},indent=2))
raise SystemExit(bool(errors))
