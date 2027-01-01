"""115 reproducible multi-turn queries on actual archived products; 30 comparisons.
This checks constraints and provenance, not manually labeled subjective relevance."""
import os,json,time
from pathlib import Path
from backend import master,v3
from backend.shopping import shopping_chat
from scripts.evaluate_v3 import CASES,check
if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE'):raise SystemExit('Use explicit disposable SQLite catalog')
v3.ensure_schema()
out=Path('artifacts/test-results');out.mkdir(parents=True,exist_ok=True)
transcripts=[];cases=[];comparisons=[];comparison_cases=[]
def compact(d):
 return {'text':d['text'],'language':d.get('language'),'criteria':d['preferences'].get('criteria'),'products':[{k:p.get(k) for k in ('id','name','brand','price','currency','source','score','score_breakdown','attributes','rating','review_count','product_url')} for p in d.get('products',[])],'budget_slider':bool(d.get('budget_slider')),'compared_ids':[p['id'] for p in (d.get('comparison') or {}).get('products',[])]}
def test_case(n,cat,query,budget,lang):
 case={'id':f'C{n:03d}','category':cat,'language':lang,'query':query,'budget':budget,'followup':'Compare first and second products'}
 cases.append(case);row={**case,'turns':[],'intent_correct':False,'budget_correct':False}
 try:
  d=shopping_chat(query);row['turns'].append(compact(d));f=d['preferences'].get('criteria',{})
  row['intent_correct']=f.get('category')==cat;row['budget_correct']=f.get('max_price')==budget
  check(d,cat,budget);assert d['language']==lang
  sid=d['session_id'];ids=[p['id'] for p in d['products']]
  # Second turn explicitly changes an attribute-free criterion, so known budget is preserved.
  follow=shopping_chat('Compare first and second products' if len(ids)>=2 else 'Show five more products',session_id=sid)
  row['turns'].append(compact(follow))
  if len(ids)>=2:assert [p['id'] for p in follow['comparison']['products']]==ids[:2]
  else:
   assert follow['preferences']['criteria']['max_price']==budget
   check(follow,cat,budget) if not ids else None
  row['status']='passed'
 except Exception as e:row.update(status='failed',error=str(e))
 transcripts.append(row)
n=0
for en,hi,te,hing,cat in CASES:
 ranges=master.price_ranges({'category':cat,'currency':'INR'}).get('INR')
 if not ranges:continue
 budget=min(ranges['max'],max(ranges['min']*2,2000 if cat not in ('Smartphones','Laptops','Televisions','Appliances') else 30000))
 for lang,q in [('en',f'{en} under ₹{budget}'),('hi',f'{hi} {budget} रुपये से कम चाहिए'),('te',f'{te} {budget} లోపు కావాలి'),('hinglish',f'{hing} {budget} ke andar chahiye')]:
  n+=1;test_case(n,cat,q,budget,lang)
 print(n,flush=True)
# Additional explicitly romanized Telugu cases and different categories, rather than duplicate transcripts.
for en,hi,te,hing,cat in CASES[:10]:
 ranges=master.price_ranges({'category':cat,'currency':'INR'})['INR'];budget=min(ranges['max'],max(ranges['min']*2,3000))
 n+=1;test_case(n,cat,f'naku {en} {budget} lopu kavali',budget,'te')
for cat in ('Other Electronics','Pet Supplies','Home & Kitchen','Computer Accessories','Smartwatches'):
 r=master.price_ranges({'category':cat,'currency':'INR'}).get('INR')
 if r:
  b=min(r['max'],max(r['min']*2,2500));n+=1;test_case(n,cat,f'{cat} under ₹{b}',b,'en')
# Pick actual products directly; assert every price and recorded specification row.
for cat in master.catalog_categories():
 products,_=master.recommend({'category':cat['name'],'currency':'INR'},limit=5)
 if len(products)<2:continue
 for pair in ([products[0],products[1]],[products[-1],products[0]]):
  if len(comparisons)>=30:break
  ids=[p['id'] for p in pair];case={'id':f'P{len(comparisons)+1:03d}','category':cat['name'],'ids':ids};comparison_cases.append(case)
  try:
   d=master.comparison(ids);assert [p['id'] for p in d['products']]==ids
   for p in d['products']:
    src=master.get_product(p['id']);assert p['price']==src['price'] and p['specs']==src['specs']
   comparisons.append({**case,'status':'passed','rows':d['rows']})
  except Exception as e:comparisons.append({**case,'status':'failed','error':str(e)})
 if len(comparisons)>=30:break
summary={'catalog_count':sum(__import__('backend.catalog',fromlist=['stats']).stats().values()),'chat_cases':len(cases),'chat_passed':sum(x['status']=='passed' for x in transcripts),'intent_correct':sum(x['intent_correct'] for x in transcripts),'budget_correct':sum(x['budget_correct'] for x in transcripts),'comparison_cases':len(comparisons),'comparison_passed':sum(x['status']=='passed' for x in comparisons),'failed_cases':[{'id':x['id'],'error':x.get('error')} for x in transcripts if x['status']!='passed']}
for path,data in [(out/'acceptance-summary.json',summary),(out/'conversation-transcripts.json',transcripts),(out/'comparisons.json',comparisons),(Path('tests/conversation_cases.json'),cases),(Path('tests/recommendation_cases.json'),comparison_cases)]:
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2))
print(summary)
raise SystemExit(summary['chat_passed']!=len(cases) or summary['comparison_passed']!=len(comparison_cases))
