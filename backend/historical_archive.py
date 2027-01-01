"""Read-only archive discovery, explicitly not a current product-price feed."""
import os
from backend import master
from backend.purchase import retailer_link
from backend.product_title import annotate_product as _annotate_title

NOTE='Historical facts from a third-party dataset. Publication date is not a verified price-observation date. Not a live offer, availability claim, or active recommendation.'

def ready(c):
 if os.getenv('DATABASE_URL'):
  return master.q(c,"SELECT to_regclass('public.retailer_archive_variants_v45') IS NOT NULL").fetchone()[0]
 return bool(master.q(c,"SELECT 1 FROM sqlite_master WHERE name='retailer_archive_variants_v45'").fetchone())

def status():
 with master.transaction(readonly=True) as c:
  if not ready(c):return {'status':'not imported','total':0,'sources':[]}
  rows=master.q(c,'SELECT s.source_url,s.license,s.published_on,v.category,COUNT(*),COUNT(v.historical_price),COUNT(v.product_url) FROM retailer_archive_variants_v45 v JOIN retailer_archive_sources_v45 s ON s.source_id=v.source_id GROUP BY s.source_url,s.license,s.published_on,v.category ORDER BY v.category,s.source_url').fetchall()
  sources=[dict(zip(['source','license','published_on','category','variants','historical_prices','recorded_product_urls'],r)) for r in rows]
  return {'status':'historical facts only','total':sum(s['variants'] for s in sources),'sources':sources,'active_offer_count':0,'note':'Source-specific variant identities. Not merged into active recommendations, not live offers, and URL reachability and availability are unverified.'}

def search(category,query='',brand=None,max_price=None,limit=20,offset=0):
 # Bind literal filters. Wildcard syntax supplied by a customer is treated as text.
 tokens=query.casefold().split()
 clauses=['v.category=?'];args=[category]
 if brand:clauses.append('LOWER(v.brand)=?');args.append(brand.strip().casefold())
 if max_price is not None:clauses.append('v.historical_price IS NOT NULL AND v.historical_price<=?');args.append(max_price)
 for token in tokens:
  escaped=token.replace('!','!!').replace('%','!%').replace('_','!_')
  clauses.append("LOWER(v.name || ' ' || COALESCE(v.brand,'') || ' ' || COALESCE(v.model,'')) LIKE ? ESCAPE '!'");args.append('%'+escaped+'%')
 base=' FROM retailer_archive_variants_v45 v JOIN retailer_archive_sources_v45 s ON s.source_id=v.source_id WHERE '+' AND '.join(clauses)
 fields=['name','category','brand','model','colour','ram','storage','historical_price','currency','recorded_product_url','source','license','published_on']
 with master.transaction(readonly=True) as c:
  if not ready(c):return {'items':[],'total':0,'limit':limit,'offset':offset,'status':'not imported','note':NOTE}
  total=master.q(c,'SELECT COUNT(*)'+base,args).fetchone()[0]
  raw=master.q(c,'SELECT v.name,v.category,v.brand,v.model,v.colour,v.ram,v.storage,v.historical_price,v.currency,v.product_url,s.source_url,s.license,s.published_on'+base+' ORDER BY LOWER(v.name),v.variant_key,v.source_id LIMIT ? OFFSET ?',(*args,limit,offset)).fetchall()
 items=[]
 for row in raw:
  item=dict(zip(fields,row));url=retailer_link(item['recorded_product_url'])
  item['recorded_product_url']=url[1] if url and url[0]=='Flipkart' else None
  item.update(price_kind='historical_dataset',retailer='Flipkart (source-reported)',availability=None)
  items.append(_annotate_title(item))
 return {'items':items,'total':total,'limit':limit,'offset':offset,'status':'historical facts only','note':NOTE}
