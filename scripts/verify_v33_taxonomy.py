"""Reclassify a disposable, previously isolated real core archive and verify known defects.
Never run against an external database. Usage: SQLITE_FILE=... python -m scripts.verify_v33_taxonomy
Optional BASELINE_TRANSCRIPTS points to the decoded V3.2 real transcript artifact.
"""
import collections,hashlib,json,os,time,re
from pathlib import Path
from backend import master,v3
from backend.catalog import transaction
from backend.shopping import shopping_chat
from backend.taxonomy import classify,colour_conflict,norm
if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE'):raise SystemExit('Explicit disposable local SQLite required')
out=Path('artifacts/test-results');out.mkdir(exist_ok=True,parents=True)
def state():
 h=hashlib.sha256();cats=collections.Counter();rows={};conflicts=[]
 with transaction() as c:
  for pid,payload,cat,typ,attr in c.execute('SELECT p.id,p.payload,c.name,pc.product_type,pc.attributes_json FROM products p JOIN product_classifications pc ON pc.product_id=p.id JOIN categories c ON c.id=pc.category_id ORDER BY p.id'):
   h.update(pid.encode());h.update(payload.encode());cats[cat]+=1
   rows[pid]=(cat,typ)
   p=json.loads(payload)
   if colour_conflict(p):conflicts.append({'id':pid,'title':p['name'],'retained_colour':p.get('specs',{}).get('color'),'searchable_colour':json.loads(attr).get('colour')})
  sources=dict(c.execute('SELECT dataset_id,COUNT(*) FROM product_sources GROUP BY dataset_id').fetchall())
  fk=c.execute('PRAGMA foreign_key_check').fetchall()
 assert sum(sources.values())==45650 and len(rows)==45650 and 'PromptCloudHQ/flipkart-products' not in sources and not fk
 return {'sha256':h.hexdigest(),'categories':dict(cats),'sources':sources,'foreign_key_errors':len(fk),'rows':rows,'conflicts':conflicts}
old=state();started=time.monotonic()
changed=master.migrate(force=True);v3.ensure_schema()
new=state()
assert changed==45650 and old['sha256']==new['sha256'] and new['sources']==old['sources']
assert not any(x['searchable_colour'] for x in new['conflicts'])
changes=collections.Counter((old['rows'][i],new['rows'][i]) for i in old['rows'] if old['rows'][i]!=new['rows'][i])
queries=[
 ('Q01','shoes under ₹2000','Footwear',2000),
 ('Q02','watches under ₹2000','Watches',2000),
 ('Q03','Samsung smartphones under ₹30000','Smartphones',30000),
 ('Q04','cameras under ₹2000','Cameras',2000),
 ('Q05','furniture under ₹2000','Furniture',2000),
 ('Q06','tablets under ₹2000','Tablets',2000),
 ('Q07','books under ₹2000','Books & Stationery',2000),
 ('Q08','smartwatches under ₹2500','Smartwatches',2500),
 ('Q09','red shoes under ₹2000','Footwear',2000),
 ('Q10','phone under ₹30000','Smartphones',30000),
 ('Q11','laptop under ₹30000','Laptops',30000),
 ('Q12','rice under ₹1000','Groceries',1000),
]
# Independent checks for the observed failures, not a claim of human relevance.
contradictions={
 'Q01':r'flat (?:wire|blade|tin)|extension cord|paint brush|daily planner|wiper blade',
 'Q02':r'coin batter|button cell batter|strap band|screen guard|watch charger',
 'Q03':r'micro\s?sd|memory card|guru music',
 'Q04':r'back cover|lens protector|mounting bracket|junction box|dummy camera|dummy cctv|lens wipes|lens cleaning|sdhc|sdxc|rechargeable battery for|capture card',
 'Q05':r'desk mat|desk calendar|paperweight|glue for adhesion|powered fan|mobile stand',
 'Q06':r'cover case|case cover|tempered glass|screen protector|tablet stand|writing tablet|external hard drive|stylus pen',
 'Q07':r'pen knife|ballpoint pen|marker pen',
 'Q08':r'charging cable|screen guard|charger cable|strap band',
 'Q10':r'phone holster|phone pouch|micro\s?sd|memory card|charger cable',
 'Q11':r'usb type c to hdmi|usb c to vga|converter cable|charger for|laptop sleeve|laptop bag',
 'Q12':r'rice paste|rice powder|puffed rice|poha|rice flour',
}
checks=[]
for cid,query,cat,budget in queries:
 result=shopping_chat(query);criteria=result['preferences']['criteria'];products=result['products']
 recs=[{k:p.get(k) for k in ('id','name','category','product_type','brand','price','currency','attributes','source_url','score')} for p in products]
 valid=criteria['category']==cat and criteria['max_price']==budget
 for p in products:
  stored=master.get_product(p['id']);valid &= bool(stored and stored['price']==p['price'] and p['category']==cat and p['price']<=budget and p['currency']=='INR')
  if cid=='Q03':valid &= norm(p['brand'])=='samsung'
  if cid=='Q07':valid &= p['product_type']=='Books'
  if cid=='Q12':valid &= p['product_type']=='Rice'
  if cid=='Q09':valid &= norm(p['attributes'].get('colour',{}).get('value'))=='red'
 violations=[p['id'] for p in products if cid in contradictions and re.search(contradictions[cid],p['name'],re.I)]
 checks.append({'observed_contradictions':violations,'id':cid,'query':query,'criteria':criteria,'response':result['text'],'products':recs,'constraint_check':bool(valid)})
 print(cid,len(recs),[p['name'][:75] for p in recs],flush=True)
baseline_file=os.getenv('BASELINE_TRANSCRIPTS')
baseline_checks=[]
if baseline_file:
 cases=json.loads(Path(baseline_file).read_text())
 for c in cases:
  if c['id'] not in ('C001','C025','C049','C061','C085','C089','C093','C097','C115'):continue
  for p in c['turns'][0]['products']:
   if p['id'] in new['rows']:
    baseline_checks.append({'case':c['id'],'id':p['id'],'title':p['name'],'before':old['rows'][p['id']],'after':new['rows'][p['id']],'old_colour':p['attributes'].get('colour'),'new_colour':master.get_product(p['id'])['attributes'].get('colour')})
summary={'records':changed,'raw_payload_sha256_before':old['sha256'],'raw_payload_sha256_after':new['sha256'],'sources':new['sources'],'category_counts_before':old['categories'],'category_counts_after':new['categories'],'changed_category_or_type':sum(changes.values()),'transitions':[{'before':list(k[0]),'after':list(k[1]),'count':v} for k,v in changes.most_common()],'conflicting_colour_count':len(new['conflicts']),'conflicting_colour_searchable_after':sum(bool(x['searchable_colour']) for x in new['conflicts']),'foreign_key_errors':new['foreign_key_errors'],'elapsed_s':round(time.monotonic()-started,2),'query_count':len(checks),'constraint_checks_passed':sum(x['constraint_check'] for x in checks),'known_title_contradictions':sum(len(x['observed_contradictions']) for x in checks),'not_human_relevance_metric':True}
for filename,value in [('v33-taxonomy-summary.json',summary),('v33-targeted-recommendations.json',checks),('v33-baseline-reclassification.json',baseline_checks)]:
 (out/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2))
# A human evaluation packet with deliberately blank relevance grades; no artificial precision.
packet=[{'query':x['query'],'criteria':x['criteria'],'items':[{'id':p['id'],'title':p['name'],'price':p['price'],'currency':p['currency'],'source_url':p['source_url'],'grade':None} for p in sorted(x['products'],key=lambda x:x['id'])]} for x in checks]
(out/'v33-human-review-packet.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False),flush=True)
assert all(x['constraint_check'] and not x['observed_contradictions'] for x in checks)
