"""Run 110 distinct, database-backed shopping conversations against the retained catalog.
No network, synthetic products, or live writes. Pass SQLITE_FILE pointing to a staged copy.
"""
import json,os,time
from pathlib import Path
from backend import master
from backend.shopping import shopping_chat,target

# 22 distinct product requests × 5 interaction styles. Product-type/category budgets
# are derived from actual database ranges rather than hard-coded assumptions.
PROMPTS=['running shoes','sneakers','shirts','sarees','kurtis','watches','smartwatch','smartphone','laptop','television','headphones','earbuds','refrigerator','shampoo','rice','tea','furniture','camera','tablet','keyboard','bags','books']
STYLES=['slider','written range','brand and budget','refinement','memory and comparison']
def check_result(d,expected_cat,minimum=None,maximum=None):
 ps=d.get('products',[]);assert len(ps)<=5
 assert len({p['id'] for p in ps})==len(ps)
 assert len({p['fingerprint'] for p in ps})==len(ps)
 f=d['preferences'].get('criteria',{})
 assert f.get('category')==expected_cat,(f,expected_cat,d['text'])
 for p in ps:
  raw=master.get_product(p['id'])
  assert raw and raw['name']==p['name'] and raw['price']==p['price'] and raw['source']==p['source']
  assert p['category']==expected_cat,(p['name'],p['category'],expected_cat)
  assert minimum is None or p['price']>=minimum
  assert maximum is None or p['price']<=maximum
  assert p['price_kind']=='historical_dataset'
  if f.get('brand'):assert master.norm(p['brand'])==master.norm(f['brand'])
  for k,v in (f.get('attributes') or {}).items():
   a=p['attributes'].get(k);assert a is not None
   if isinstance(v,dict):
    assert v.get('min') is None or a['number']>=v['min']
    assert v.get('max') is None or a['number']<=v['max']
   else:assert master.norm(a['value']) in [master.norm(x) for x in (v if isinstance(v,list) else [v])]
 if len(ps)>1 and d.get('comparison'):
  assert [x['id'] for x in d['comparison']['products']]==[x['id'] for x in ps]
 return ps
def main():
 if os.getenv('DATABASE_URL'):raise SystemExit('Refusing to run evaluation against PostgreSQL/production')
 if not master.ready():raise SystemExit('Run the staged master migration first')
 details=[];start=time.monotonic()
 for prompt in PROMPTS:
  cat,typ,query=target(prompt)
  expected={'category':cat,'currency':'INR',**({'product_type':typ} if typ else {}),**({'q':query} if query else {})}
  base=master.facets(expected);rr=base['price_ranges'].get('INR')
  if not rr:raise AssertionError((prompt,'no fixture coverage'))
  lo,hi=rr['min'],rr['max']
  for style in STYLES:
   entry={'prompt':prompt,'style':style};t=time.monotonic()
   try:
    if style=='written range':
     d=shopping_chat(f'I need {prompt} between ₹{lo} and ₹{hi}')
     assert d['products'];assert d['preferences']['budget_confirmed'];assert not d['preferences']['criteria'].get('brand')
     check_result(d,cat,lo,hi)
    else:
     initial=shopping_chat('I need '+prompt)
     assert initial.get('budget_slider') and not initial['products'],initial['text']
     sid=initial['session_id']
     assert initial['budget_slider']['min']==lo and initial['budget_slider']['max']==hi
     if style=='brand and budget' and base['brands']:
      brand=base['brands'][0]['value']
      d=shopping_chat('Choose brand',session_id=sid,action={'type':'refine','brand':brand})
      assert d['preferences']['criteria']['brand']==brand
     d=shopping_chat('Apply budget',session_id=sid,action={'type':'budget','min_price':lo,'max_price':hi})
     ps=check_result(d,cat,lo,hi);assert ps,d['text']
     if style=='refinement':
      actual=d['products'][0]
      attr=next(((k,v['value']) for k,v in actual['attributes'].items() if k in ('colour','size','ram_gb','resolution','material','net_weight_g','screen_inches','pack_size','network','gender')),None)
      if attr:
       k,v=attr
       after=shopping_chat('Apply recorded feature',session_id=sid,action={'type':'refine','attributes':{k:v}})
       check_result(after,cat,lo,hi);assert after['products'],after['text']
      elif d['refinements']['brands']:
       b=d['refinements']['brands'][0]['value']
       after=shopping_chat('Apply recorded brand',session_id=sid,action={'type':'refine','brand':b})
       assert check_result(after,cat,lo,hi)
     if style=='memory and comparison':
      if len(ps)>2:
       comp=shopping_chat('Compare product 1 and product 3',session_id=sid)
       assert [p['id'] for p in comp['comparison']['products']]==[ps[0]['id'],ps[2]['id']]
      # Ensure same category and budget memory; no unwanted reset or repeated products.
      more=shopping_chat('Show five more products',session_id=sid)
      nxt=check_result(more,cat,lo,hi);assert not ({p['id'] for p in ps}&{p['id'] for p in nxt})
      increased=shopping_chat('Increase my budget by ₹500',session_id=sid)
      assert increased['preferences']['criteria']['max_price']==hi+500
      check_result(increased,cat,lo,hi+500)
    entry.update(passed=True,seconds=round(time.monotonic()-t,3))
   except Exception as e:
    entry.update(passed=False,error=str(e) or type(e).__name__);print('FAIL',entry,flush=True)
   details.append(entry)
  print(prompt,':',sum(x['passed'] for x in details[-5:]),'/5',flush=True)
 report={'scenarios':len(details),'passed':sum(x['passed'] for x in details),'failed':sum(not x['passed'] for x in details),'elapsed_seconds':round(time.monotonic()-start,2),'details':details}
 (Path(__file__).resolve().parents[1]/'docs'/'shopping-evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
 print({k:v for k,v in report.items() if k!='details'},flush=True)
 if report['failed']:raise SystemExit(1)
if __name__=='__main__':main()
