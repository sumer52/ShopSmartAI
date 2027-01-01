"""100+ actual-catalog conversations, offline; no production sessions or provider quotas."""
import os,json,time,sys
from pathlib import Path
from backend import master,v3
from backend.shopping import shopping_chat,target

# 25 lexical/category variants across 4 languages; queries checked against actual records.
CASES=[
 ('shoes','जूते','షూస్','joote','Footwear'),('black shoes','काले जूते','నలుపు షూస్','kala joote','Footwear'),
 ('phone','फोन','ఫోన్','phone','Smartphones'),('smartphone','स्मार्टफोन','స్మార్ట్‌ఫోన్','smartphone','Smartphones'),
 ('laptop','लैपटॉप','ల్యాప్‌టాప్','laptop','Laptops'),('tv','टीवी','టీవీ','tv','Televisions'),
 ('watch','घड़ी','వాచ్','watch','Watches'),('headphones','हेडफोन','హెడ్‌ఫోన్స్','headphones','Headphones'),
 ('earphones','ईयरफोन','ఇయర్‌ఫోన్స్','earphones','Headphones'),('kurti','कुर्ती','కుర్తీ','kurti','Clothing'),('saree','साड़ी','చీర','saree','Clothing'),
 ('clothing','कपड़े','బట్టలు','kapde','Clothing'),('Samsung phone','सैमसंग फोन','శామ్‌సంగ్ ఫోన్','Samsung phone','Smartphones'),
 ('Samsung TV','सैमसंग टीवी','శామ్‌సంగ్ టీవీ','Samsung TV','Televisions'),('Nike shoes','नाइकी जूते','నైక్ షూస్','Nike joote','Footwear'),
 ('red shoes','लाल जूते','ఎరుపు షూస్','laal joote','Footwear'),('white shoes','सफेद जूते','తెలుపు షూస్','safed joote','Footwear'),
 ('blue shoes','नीले जूते','నీలం షూస్','neela joote','Footwear'),
 ('rice','rice','rice','rice','Groceries'),('shampoo','shampoo','shampoo','shampoo','Beauty & Personal Care'),
 ('refrigerator','refrigerator','refrigerator','refrigerator','Appliances'),('camera','camera','camera','camera','Cameras'),
 ('furniture','furniture','furniture','furniture','Furniture'),('tablet','tablet','tablet','tablet','Tablets'),
 ('books','books','books','books','Books & Stationery')]
def check(d,cat,budget):
 f=d['preferences']['criteria'];assert f['category']==cat,(f,cat);assert f['max_price']==budget,(f,budget)
 ps=d['products'];assert len(ps)<=5 and len({p['fingerprint'] for p in ps})==len(ps)
 assert bool(ps)==bool(master.count_matches(f)),(f,len(ps))
 for p in ps:
  assert p['category']==cat and p['price']<=budget and p['currency']=='INR'
  assert master.get_product(p['id'])['price']==p['price']
  assert p['source'].startswith('https://www.kaggle.com/datasets/')
  if f.get('brand'):assert master.norm(p['brand'])==master.norm(f['brand'])
  if f.get('brands'):assert master.norm(p['brand']) in [master.norm(x) for x in f['brands']]
  if f.get('exclude_brands'):assert master.norm(p['brand']) not in [master.norm(x) for x in f['exclude_brands']]
  for k,v in f.get('attributes',{}).items():
   a=p['attributes'][k]
   if isinstance(v,dict):
    if v.get('min') is not None:assert a['number']>=v['min']
    if v.get('max') is not None:assert a['number']<=v['max']
   else:assert master.norm(a['value']) in [master.norm(x) for x in (v if isinstance(v,list) else [v])]
 if d.get('comparison'):assert [p['id'] for p in d['comparison']['products']]==[p['id'] for p in ps]

def main():
 if os.getenv('DATABASE_URL') or not os.getenv('SQLITE_FILE'):raise SystemExit('Use an explicit local staged SQLite file')
 v3.ensure_schema();results=[];start=time.monotonic()
 for en,hi,te,hing,cat in CASES:
  # Use bounded, real price range; language aliases exercise filters rather than translation guesses.
  r=master.price_ranges({'category':cat,'currency':'INR'})['INR'];budget=min(r['max'],max(r['min']*2,2000 if cat not in ('Smartphones','Laptops','Televisions','Appliances') else 30000))
  for lang,msg in [('en',f'{en} under ₹{budget}'),('hi',f'{hi} {budget} रुपये से कम चाहिए'),('te',f'{te} {budget} లోపు కావాలి'),('hinglish',f'{hing} {budget} ke andar chahiye')]:
   row={'language':lang,'query':msg,'category':cat}
   try:
    d=shopping_chat(msg);check(d,cat,budget);assert d['language']==lang;row.update(status='passed',products=len(d['products']))
   except Exception as e:row.update(status='failed',error=str(e))
   results.append(row)
  print(en, sum(x['status']=='passed' for x in results[-4:]),'/4',flush=True)
 # Additional full conversations exercising actions, modes and combined budgets.
 def run(name,fn):
  row={'query':name,'language':'en'}
  try:fn();row['status']='passed'
  except Exception as e:row.update(status='failed',error=str(e))
  results.append(row);print(name,row['status'],flush=True)
 def flow():
  d=shopping_chat('shoes',shopping_mode='guided');assert d['budget_slider'] and not d['products']
  sid=d['session_id'];rr=d['budget_slider'];d=shopping_chat('apply budget',session_id=sid,action={'type':'budget','min_price':rr['min'],'max_price':2000});check(d,'Footwear',2000)
  d=shopping_chat('Show only black colour',session_id=sid);check(d,'Footwear',2000);assert d['preferences']['criteria']['attributes']['colour']=='black'
  d=shopping_chat('Samsung TV under ₹40000',session_id=sid);check(d,'Televisions',40000);assert not d['preferences']['criteria']['attributes'].get('colour')
 run('guided budget, colour, context switch',flow)
 def quick():
  d=shopping_chat('smartphone',shopping_mode='quick');assert d['products'] and d['shopping_mode']=='quick'
 run('quick without budget',quick)
 def multi():
  d=shopping_chat('I have ₹50000. Recommend a smartphone, smartwatch and earphones.');assert d['bundles']
  for b in d['bundles']:assert b['total']<=50000 and len(b['products'])==3 and abs(sum(p['price'] for p in b['products'])-b['total'])<.02
 run('combined budget',multi)
 def gift():
  d=shopping_chat('Help me find a gift');sid=d['session_id'];assert not d['products']
  d=shopping_chat('for mother birthday',session_id=sid);assert d['preferences']['recipient']=='mother'
  d=shopping_chat('watches under ₹2000',session_id=sid);assert d['products'] and d['preferences']['recipient']=='mother'
 run('gift conversation',gift)
 def compare():
  d=shopping_chat('smartphone under ₹30000',shopping_mode='advisor');assert d.get('tradeoffs')
  d=shopping_chat('compare products 1 and 2',session_id=d['session_id']);assert len(d['comparison']['products'])==2
 run('advisor and compare',compare)
 def multibrand():
  d=shopping_chat('Nike or Puma shoes under ₹2000');check(d,'Footwear',2000);assert set(d['preferences']['criteria']['brands'])=={'Nike','Puma'}
  d=shopping_chat('exclude Nike',session_id=d['session_id']);check(d,'Footwear',2000);assert 'Nike' in d['preferences']['criteria']['exclude_brands']
 run('multiple brands and exclusion',multibrand)
 def related():
  d=shopping_chat('Samsung TV under ₹40000');p=d['products'][0]
  for a in v3.related(p['id'],{'max_price':40000},'cheaper'):assert a['price']<p['price'] and a['price']<=40000
  assert v3.reviews(p['id'])['status']=='blocked' and v3.size_assistance(p['id'])['status']=='unknown'
  assert v3.compatibility(p['id'],d['products'][1]['id'])['status']=='unknown'
 run('related, reviews, size and compatibility',related)
 summary={'scenarios':len(results),'passed':sum(x['status']=='passed' for x in results),'failed':sum(x['status']=='failed' for x in results),'elapsed_seconds':round(time.monotonic()-start,2),'results':results}
 path=Path(os.getenv('V3_EVAL_OUTPUT','docs/v3-evaluation.json'));path.write_text(json.dumps(summary,ensure_ascii=False,indent=2))
 print({k:v for k,v in summary.items() if k!='results'})
 return 1 if summary['failed'] else 0
if __name__=='__main__':sys.exit(main())
