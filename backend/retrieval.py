"""Hybrid catalog retrieval: exact model names, indexed full-text and structured evidence."""
import re, os, json
from backend.catalog import transaction,adapt,find
from backend.engine import rank
STOP=set('the a an and or for with in is it of to on my me want buy find show best good cheap under budget recommend product products latest price please'.split())
EXPAND={
 'coding':['programming','16 GB RAM','SSD'],'programming':['coding','16 GB RAM','SSD'],
 'gaming':['RTX','GTX','Radeon RX','gaming'],'lightweight':['portable','thin','lightweight'],
 'wireless':['Bluetooth','TWS','wireless'],'noise cancellation':['ANC','active noise cancellation'],
 'anc':['ANC','active noise cancellation'],'battery':['5000 mAh','6000 mAh','battery'],
 'fast charging':['fast charging','charging'],'camera':['camera','MP'],'5g':['5G'],
}

ACCESSORY={
 'Smartphones':r'\b(?:case|pouch|cover|screen protector|tempered glass|charger|charging cable|adapter|mount|holder|wallet|bumper|lens protector|back skin|strap|stand|dock|holster|sleeve|power\s?bank|arm ?bag|armband|monitor|splitter|charging pad|charging station|ring holder|selfie stick|tripod|charger case|charging case|stickers?|decals?|mouse ?pad)\b|\bcompatible with\b|\bfor (?:apple |samsung |google )?(?:iphone|galaxy|pixel|oneplus|redmi)\b',
 'Laptops':r'\b(?:laptop bag|laptop sleeve|laptop backpack|laptop stand|laptop charger|laptop adapter|laptop cover|laptop skin|laptop cooling pad|replacement battery|keyboard cover|mouse ?pads?|stickers?|decals?|cooling pads?)\b|\bcompatible (?:for|with)\b',
 'Headphones':r'\b(?:splitter|audio jack splitter|protective case|replacement ear pads|ear pads|ear cushions|earphone cover|headphone stand|headphone case|earbuds case|charging case|audio adapter|bluetooth adapter|replacement cable|headphone holder)\b|\bfor (?:headphones|earbuds|airpods)\b',
}
def is_catalog_item(row,query=''):
 cat=row.get('category','');name=row.get('name','').lower()
 # Primary-item identity guard (2026-12-30 audit): a record whose actual
 # object belongs to another category (AC remote holder as Air
 # Conditioner, monitor as Headphones, printer+warranty as Protection
 # Plan, case fan / phone as Sports & Fitness, batteries / capture card
 # as Toys & Games, shoe liners as Shoes, Apple Pencil as Stationery,
 # backpack as Jeans, genuine laptop in Computer Accessories, Garmin
 # smartwatch in Fashion Accessories) never enters strict search /
 # recommend / compare / chat pools for the stored category. Uncertain
 # identity is not excluded here; validate_product owns that gate.
 from backend.identity import accessory_evidence,identity_mismatch,DEVICE_CATEGORIES
 if identity_mismatch(row.get('name',''),cat,row.get('product_type')):return False
 # Standalone plans belong only to Services & Plans; a physical product
 # with an included warranty is still the physical product.
 if re.search(r'\b(?:extended warranty|warranty plan|protection plan|accidental damage protection|insurance plan|repair service)\b',name):
  if cat!='Services & Plans' and not re.search(r'\b(?:printer|desktop|laptop|notebook|macbook|television|smart tv|led tv|refrigerator|washing machine|air conditioner|smartphone|mobile phone|tablet|monitor)\b',name):return False
 if cat=='Headphones':
  head=re.search(r'\b(?:headphones?|earphones?|ear\s?buds?|headsets?|neckband|tws|airpods)\b',name)
  if not head:return False
  # Accessory noun before the audio noun = accessory; a genuine earbud
  # title mentioning its charging case later stays a device.
  if re.search(r'\b(?:cleaning|brush|pouch|carrying|protector|replacement|ear hooks|ear tips|anti-lost|cable string|adapter|transmitter|receiver|power bank|splitter|audio jack|output cable|charging cable|holder|ear pads|ear cushions|skin|case cover|case for|silicone strap)\b',name[:head.start()]):return False
  if re.search(r'\bfor (?:apple |wireless )?(?:earbuds|headphones|earphones|airpods)\b',name[:120]):return False
 if cat=='Laptops':
  # The dedicated laptop dataset records device specifications. An unstructured
  # catalog title must itself demonstrate that it is a computer, not a cable.
  if not (row.get('specs',{}).get('ram_gb') or row.get('specs',{}).get('cpu_name')):
   if not re.search(r'\b(?:laptop|notebook|macbook|chromebook|thinkpad|vivobook|ideapad|omnibook|yoga slim)\b',name):return False
   if not re.search(r'\b(?:intel|ryzen|celeron|pentium|core i[3579]|core ultra|snapdragon|[0-9]+\s*gb\s*(?:ram|ssd|lpddr)|m[1-9] chip|chromebook)\b',name):return False
  # Accessory compound as lead object only; a laptop bundled with a bag,
  # charger or sleeve later in the title is still a laptop.
  lead=re.split(r'[|;]',name,maxsplit=1)[0]
  m=re.search(r'\b(?:power cord|power cable|mouse pad|mousepad|backpack|sleeve|cooling pad|laptop stand|laptop bag|keyboard cover|replacement adapter|replacement battery)\b',lead)
  dev=re.search(r'\b(?:laptop|notebook|macbook|chromebook|thinkpad|vivobook|ideapad|omnibook|yoga slim)\b',lead)
  if m and (not dev or m.start()<dev.start() or lead[dev.end():m.start()].strip(' -')==''):return False
 # Lead-phrase accessory evidence for every device category, incl. ones
 # without a pattern above (Tablets/TVs/watches/cameras). No blanket
 # keyword rejects: bundled accessories after the device head-noun pass.
 if cat in DEVICE_CATEGORIES and accessory_evidence(row.get('name','')):return False
 if query:
  q=' '.join(query.lower().split())
  # Named models must appear as a contiguous model phrase, not scattered numbers
  # in compatibility lists. Ignore an optional manufacturer prefix only.
  phrase=re.sub(r'[^a-z0-9]+',' ',q).strip()
  phrase=re.sub(r'(iphone|pixel)(\d+)',r'\1 \2',phrase)
  normalized=re.sub(r'[^a-z0-9]+',' ',name).strip()
  if not re.search(r'\b'+re.escape(phrase)+r'\b',normalized):return False
  if cat=='Smartphones' and re.fullmatch(r'iphone \d{1,2}',phrase):
   if re.search(r'\b'+re.escape(phrase)+r' (?:pro|plus|mini|e)\b',normalized):return False
 return True

def canonical_tokens(text):
 return list(dict.fromkeys(x.lower() for x in re.findall(r'[A-Za-z0-9]+',str(text)) if x.lower() not in STOP and len(x)>0))[:8]
def exact_name(query,category=None,budget=None,limit=30):
 query=re.sub(r'(?i)(iphone|pixel)(\d+)',r'\1 \2',query)
 tokens=canonical_tokens(query)
 if not tokens:return []
 args=[];where=[]
 if category:where.append('category=?');args.append(category)
 if budget is not None:where+=['currency=?','price<=?'];args+=['INR',budget]
 for token in tokens:
  where.append('lower(name) LIKE ?');args.append('%'+token+'%')
 sql='SELECT payload FROM products WHERE '+' AND '.join(where)+' ORDER BY price ASC,id ASC'
 result=[]
 with transaction(readonly=True) as c:
  cursor=c.execute(adapt(sql),args)
  while batch:=cursor.fetchmany(200):
   for row in batch:
    p=json.loads(row[0])
    if is_catalog_item(p,query):result.append(p)
    if len(result)>=limit:return result
 return result
def lexical(category,budget,terms,limit=240):
 words=canonical_tokens(' '.join(terms))
 if not words:return []
 args=[];where=[]
 if category:where.append('category=?');args.append(category)
 if budget is not None:where+=['currency=?','price<=?'];args+=['INR',budget]
 if os.getenv('DATABASE_URL'):
  query=' | '.join(words)
  where.append("to_tsvector('simple',search_text) @@ to_tsquery('simple',?)");args.append(query)
  sql="SELECT payload FROM products WHERE "+' AND '.join(where)+" ORDER BY ts_rank_cd(to_tsvector('simple',search_text),to_tsquery('simple',?)) DESC,price ASC LIMIT ?"
  args += [query,limit]
 else:
  where.append('('+' OR '.join('search_text LIKE ?' for _ in words)+')');args+=['%'+w+'%' for w in words]
  sql='SELECT payload FROM products WHERE '+' AND '.join(where)+' ORDER BY price ASC LIMIT ?';args.append(limit)
 with transaction(readonly=True) as c:rows=c.execute(adapt(sql),args).fetchall()
 return [json.loads(r[0]) for r in rows]
def numeric(field):
 if os.getenv('DATABASE_URL'):
  x=f"(payload::jsonb->'specs'->>'{field}')"
  return f"(CASE WHEN {x} ~ '^[0-9]+([.][0-9]+){{0,1}}$' THEN {x}::double precision ELSE NULL END)"
 return f"CAST(json_extract(payload,'$.specs.{field}') AS REAL)"
def structured(category,budget,p,limit=300):
 args=[category];where=['category=?'];score=[]
 if budget is not None:where+=['currency=?','price<=?'];args+=['INR',budget]
 priorities=set(p.get('priorities',[]));requirements=p.get('required',{})
 if category=='Laptops':
  ram=numeric('ram_gb');storage=numeric('storage_gb');weight=numeric('weight_kg')
  if os.getenv('DATABASE_URL'):where.append("(payload::jsonb->'specs'->>'cpu_name' IS NOT NULL OR payload::jsonb->'specs'->>'ram_gb' IS NOT NULL)")
  else:where.append("(json_extract(payload,'$.specs.cpu_name') IS NOT NULL OR json_extract(payload,'$.specs.ram_gb') IS NOT NULL)")
  if 'ram_gb' in requirements:score.append(f"CASE WHEN {ram}>={float(requirements['ram_gb'])} THEN 6 ELSE 0 END")
  if 'min_storage_gb' in requirements:score.append(f"CASE WHEN {storage}>={float(requirements['min_storage_gb'])} THEN 6 ELSE 0 END")
  if priorities & {'coding','programming','gaming'}:score.append(f'CASE WHEN {ram}>=16 AND {storage}>=256 THEN 4 ELSE 0 END')
  if priorities & {'office','college'}:score.append(f'CASE WHEN {ram}>=8 AND {storage}>=128 THEN 2 ELSE 0 END')
  if priorities & {'portable','lightweight'}:score.append(f'CASE WHEN {weight}<=1.6 THEN 3 ELSE 0 END')
  if 'gaming' in priorities:score.append("CASE WHEN lower(search_text) LIKE '%rtx%' OR lower(search_text) LIKE '%gtx%' OR lower(search_text) LIKE '%radeon rx%' THEN 4 ELSE 0 END".replace('%','%%') if os.getenv('DATABASE_URL') else "CASE WHEN lower(search_text) LIKE '%rtx%' OR lower(search_text) LIKE '%gtx%' OR lower(search_text) LIKE '%radeon rx%' THEN 4 ELSE 0 END")
  if 'storage' in priorities:score.append(f'CASE WHEN {storage}>=512 THEN 3 ELSE 0 END')
 # Prefer non-empty specification records without treating missing evidence as poor performance.
 order='('+ ' + '.join(score)+') DESC,' if score else ''
 sql='SELECT payload FROM products WHERE '+' AND '.join(where)+' ORDER BY '+order+'price ASC LIMIT ?'
 with transaction(readonly=True) as c:rows=c.execute(adapt(sql),args+[limit]).fetchall()
 return [json.loads(r[0]) for r in rows]
def retrieve(p,product_query='',recent_ids=(),browse=False,exclude_ids=()):
 cat=p.get('category');budget=p.get('budget');pool=[]
 if recent_ids:
  recent=find(ids=list(recent_ids)[:12],limit=min(len(recent_ids),12))
  recent=[r for r in recent if is_catalog_item(r) and (not cat or r['category']==cat)]
  if recent:
   order={v:i for i,v in enumerate(recent_ids)}
   return sorted(recent,key=lambda r:order.get(r['id'],100)),len(recent),'recent catalog records'
  return [],0,'recent catalog records'
 if product_query:
  pool=exact_name(product_query,cat,budget,limit=300)
  if not pool:return [],0,'exact catalog model search'
  return rank(pool,p),len(pool),'exact catalog model search'
 if not cat:return [],0,'no category'
 if p.get('product_type'):
  from backend.product_search import search_catalog
  pool=search_catalog(p['product_type'],cat,budget,limit=500)
  pool=[r for r in pool if r['id'] not in set(exclude_ids)]
  return rank(pool,p),len(pool),'product type + recorded requirements'
 terms=[*p.get('priorities',[]),p.get('brand','')]
 for t in list(terms):terms.extend(EXPAND.get(t,[]))
 if p.get('required'):
  terms.extend([str(int(v))+' '+('GB RAM' if k=='ram_gb' else 'GB' if k=='min_storage_gb' else 'mAh') for k,v in p['required'].items()])
 pool=structured(cat,budget,p)+find(cat,budget,limit=160)+find(cat,budget,limit=160,ascending=True)
 if terms:pool+=lexical(cat,budget,[t for t in terms if t],limit=300)
 if browse and cat=='Laptops':
  for threshold in (30000,50000,80000,120000):pool+=find(cat,min(threshold,budget) if budget is not None else threshold,limit=75)
 excluded=set(exclude_ids)
 unique=list({r['id']:r for r in pool if is_catalog_item(r) and r['id'] not in excluded and (budget is None or (r['currency']=='INR' and r['price']<=budget))}.values())
 if browse and unique:
  # Show representative stored models across the observed price range, not four
  # near-identical variants with the same price. Keep only valid category rows.
  ranked=sorted(unique,key=lambda r:r['price']);selected=[];seen=set()
  for fraction in (.18,.40,.62,.82):
   start=min(len(ranked)-1,int((len(ranked)-1)*fraction))
   for candidate in ranked[start:start+40]+ranked[:start]:
    identity=candidate['name'].lower()
    if identity not in seen:
     seen.add(identity);selected.append(candidate);break
  return selected[:4],len(unique),'category browse (representative recorded prices)'
 return rank(unique,p),len(unique),'category + numeric filters + lexical retrieval'

