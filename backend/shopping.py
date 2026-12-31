"""Session-based shopping conversation. Models cannot invent catalog facts."""
import copy,re,uuid
from backend.session_security import SessionMissing
from backend import master,v3
from backend.taxonomy import RULES,norm
from backend.assistant import chat as legacy_chat
from backend.product_search import tokens
from backend import advisor,purchase,evidence,intent as intent_mod
from backend import conversation_state,ui_plan
from backend.product_title import display_name as _display_name

CATEGORY_ALIASES={'phone':'Smartphones','phones':'Smartphones','mobile':'Smartphones','mobiles':'Smartphones','smartphone':'Smartphones','smartphones':'Smartphones','laptop':'Laptops','laptops':'Laptops','computer':'Laptops','computers':'Laptops','tv':'Televisions','tvs':'Televisions','television':'Televisions','televisions':'Televisions','headphone':'Headphones','headphones':'Headphones','earphone':'Headphones','earphones':'Headphones','earbuds':'Headphones','shoes':'Footwear','shoe':'Footwear','footwear':'Footwear','clothes':'Clothing','clothing':'Clothing','fashion':'Clothing','accessories':'Fashion Accessories','watches':'Watches','watch':'Watches','smartwatch':'Smartwatches','smartwatches':'Smartwatches','home appliances':'Appliances','appliance':'Appliances','appliances':'Appliances','beauty':'Beauty & Personal Care','skincare':'Beauty & Personal Care','grocery':'Groceries','groceries':'Groceries','furniture':'Furniture','tablets':'Tablets','tablet':'Tablets','camera':'Cameras','cameras':'Cameras','sports':'Sports & Fitness','toys':'Toys & Games','books':'Books & Stationery','stationery':'Books & Stationery','electronics':'Other Electronics'}
def boundary(phrase):return r'(?<!\w)'+re.escape(phrase)+r'(?!\w)'
def budget_number(s):
 s=s.lower().replace(',','').strip()
 m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(k|lakh|lac|thousand|hazaar|hazar)?',s)
 if not m:return None
 return float(m[1])*{'k':1000,'thousand':1000,'hazaar':1000,'hazar':1000,'lakh':100000,'lac':100000,None:1}[m[2]]
AMOUNT=r'(?:₹\s*|rs\.?\s*|inr\s*)?(\d[\d,]*(?:\.\d+)?\s*(?:k\b|lakh\b|lac\b|thousand\b|hazaar\b|hazar\b)?)'
# A number followed by a spec unit (8 GB RAM, 5000 mAh, 55 inch, 2 years)
# or another digit is a specification/model number, never a price.
SPEC_GUARD=r'(?![\d,])(?!\s*(?:gb|tb|mb|mah|hz|inch|inches|cm|mm|kg|grams?|ml|litres?|liters?|mp|megapixels?|watts?|years?|pieces?|pcs|km|rpm)\b)'
def ambiguous_budget(text):
 return intent_mod.ambiguous_budget(text)
def extract_budget(text,previous,awaiting=False):
 t=norm(text)
 if ambiguous_budget(t):return None  # caller clarifies; never silently pick one
 m=re.search(r'(?:increase|raise|extend|add|decrease|reduce|lower|cut)\s+(?:my\s+)?budget\s+by\s*'+AMOUNT+SPEC_GUARD,t)
 if m and previous is not None:
  n=budget_number(m[1]);return (None,previous+(-n if m.group(0).startswith(('decrease','reduce','lower','cut')) else n))
 m=re.search(r'(?:between|from)\s*'+AMOUNT+SPEC_GUARD+r'\s*(?:to|and|[-–])\s*'+AMOUNT+SPEC_GUARD,t)
 if not m:m=re.search(AMOUNT+SPEC_GUARD+r'\s*(?:to|[-–])\s*'+AMOUNT+SPEC_GUARD+r'\s*(?:rupees|inr|budget)?',t) if ('₹' in t or 'budget' in t or awaiting) else None
 if m:return budget_number(m[1]),budget_number(m[2])
 # Postpositions: "60 hazaar ke andar" (normalized to under), "50000 lopu".
 m=re.search(AMOUNT+SPEC_GUARD+r'\s*(?:ke andar|se kam|lopu|లోపు|से कम|के अंदर|तक)(?!\w)',t)
 if m:return (None,budget_number(m[1]))
 m=re.search(r'(?:under|below|less than|up to|upto|max(?:imum)?(?: budget)?|budget(?: is| of| to|:)?|around|within|not more than)\s*'+AMOUNT+SPEC_GUARD,t)
 if m:return (None,budget_number(m[1]))
 m=re.search(r'(?:above|at least|minimum|min)\s*'+AMOUNT+SPEC_GUARD,t)
 if m:return (budget_number(m[1]),previous)
 m=re.search(r'₹\s*(\d[\d,]*(?:\.\d+)?\s*(?:k\b|lakh\b|hazaar\b)?)',t)
 if m:return None,budget_number(m[1])
 if awaiting:
  n=budget_number(t)
  if n is not None:return None,n
 return None

# Accessory identity and natural synonyms beat the device a phrase mentions
# (audit misses: iPhone case, phone charger, watch strap, wiper blade,
# diapers, pencils, cookware, soundbar, warranty plan, football, glue,
# jigsaw, smart watch, shoe liners, laptop backpack, monitor headphone out).
TARGET_OVERRIDES=[
 (r'\b(?:iphone|phone|mobile|smartphone|tablet|ipad|laptop|macbook|watch|smart ?watch|headphones?|earbuds?|camera|tv)\s+(?:\d+\s*)?(?:case|cover|charger|charging cable|cable|strap|band strap|sleeve|screen protector|screen guard|lens protector|camera lens protector|tempered glass|holder|stand|mount|backpack|bag|skin|mouse pad|cooling pad)\b','Computer Accessories','Device Accessories','match'),
 (r'\b(?:case|cover|charger|charging cable|cable|strap|band strap|sleeve|screen protector|screen guard|lens protector|camera lens protector|tempered glass|holder|stand|mount)\s+(?:for|compatible with)\b','Computer Accessories','Device Accessories',None),
 (r'\b(?:phone charger|mobile charger|laptop charger|usb cable|charging cable|data cable|watch strap|watch band|band strap|monitor headphone out|headphone splitter|mouse pad|laptop backpack|laptop sleeve|laptop bag|power bank|usb hub|webcam|pendrive|flash drive|memory card)\b','Computer Accessories','Device Accessories','match'),
 (r'\bshoe liners?\b','Fashion Accessories',None,'shoe liners'),
 (r'\b(?:smart ?watch(?:es)?|smartwatch(?:es)?|fitness bands?)\b','Smartwatches','Smartwatches',None),
 (r'\b(?:car wiper(?: blades?)?|wiper blades?)\b','Automotive',None,'wiper blade'),
 (r'\b(?:baby diapers?|diapers?)\b','Baby Care',None,'diapers'),
 (r'\b(?:school pencils?|pencils?)\b','Books & Stationery',None,'pencil'),
 (r'\b(?:kitab|kitaab)\b','Books & Stationery','Books',None),
 (r'\bcookware(?: set)?\b','Home & Kitchen',None,'cookware'),
 (r'\b(?:soundbars?|sound bars?)\b','Other Electronics',None,'soundbar'),
 (r'\b(?:extended warranty(?: plan)?|warranty plan|protection plan)\b','Services & Plans',None,'warranty plan'),
 (r'\bfootballs?\b','Sports & Fitness',None,'football'),
 (r'\b(?:multipurpose glue|glue|adhesive)\b','Tools & Hardware',None,'glue'),
 (r'\bpuzzle cube\b','Toys & Games',None,'puzzle cube'),
 (r'\b(?:jigsaw puzzle|puzzles?)\b','Toys & Games',None,'puzzle'),
 (r'\b(?:labtops?|laptoops?)\b','Laptops','Laptops',None),
]
def target(text):
 t=norm(text)
 for pattern,cat,typ,query in TARGET_OVERRIDES:
  m=re.search(pattern,t)
  if m:
   q=m[0] if query=='match' else query
   if q and 'strap' in q:q='watch strap'
   if q=='monitor headphone out':q='monitor'
   return cat,typ,q
 # Multilingual category words the English rules cannot see.
 native=intent_mod.detect_category(text)
 if native and re.search(r'[\u0900-\u097f\u0c00-\u0c7f]',str(text)):
  return native,('Smartwatches' if native=='Smartwatches' else None),None
 # Exact model family name must stay intact, including numeric variants.
 m=re.search(r'\b(?:iphone|pixel)\s*\d{1,2}(?:\s*(?:pro max|pro|plus|mini|xl|e))?\b',t)
 if m:return 'Smartphones','Smartphones',m[0]
 m=re.search(r'\b(?:galaxy|redmi note|oneplus nord|oneplus|moto g|realme|iqoo neo)\s*[a-z]?\d+[a-z]?(?:\s+(?:ultra|pro plus|pro max|pro|plus|lite|fe|5g|4g)){0,2}\b',t)
 if m:return 'Smartphones','Smartphones',m[0]
 # Specific exact multi-word catalog category overrides generic aliases/rules.
 for c in sorted(master.catalog_categories() if master.ready() else [],key=lambda c:-len(c['name'])):
  if ' ' in c['name'] and re.search(boundary(norm(c['name'])),t):return c['name'],None,None
 # A book request may not produce office stationery from the shared department.
 if re.search(r'\b(?:books?|novels?|textbooks?)\b',t):return 'Books & Stationery','Books',None
 if re.search(r'\bstationery\b',t):return 'Books & Stationery',None,None
 # Explicit categories and type names; never treat an accessory as a device.
 for cat,typ,pattern in RULES:
  if re.search(pattern,t,re.I):
   if typ=='Shoes':return 'Footwear',None,None
   if cat=='Watches' and typ=='Smartwatches':return 'Smartwatches','Smartwatches',None
   if cat=='Groceries':
    if typ=='Rice':
     if re.search(r'\b(?:puffed rice|rice flakes?|rice flour|rice powder|rice paste|flattened rice|poha)\b',t):return cat,None,re.search(r'\b(?:puffed rice|rice flakes?|rice flour|rice powder|rice paste|flattened rice|poha)\b',t)[0]
     return cat,'Rice',None
    return cat,None,typ.lower().rstrip('s')
   if cat=='Beauty & Personal Care' and typ not in ('Beauty & Personal Care',):return cat,None,typ.lower() if typ in ('Shampoo','Soap') else None
   return cat,typ if typ not in ('Headphones','Watches') else None,None
 for phrase,cat in sorted(CATEGORY_ALIASES.items(),key=lambda p:-len(p[0])):
  if re.search(boundary(phrase),t):return cat,None,None
 # Newly imported category/subcategory names become targets with no code changes.
 for c in sorted(master.catalog_categories() if master.ready() else [],key=lambda c:-len(c['name'])):
  if re.search(boundary(norm(c['name'])),t):return c['name'],None,None
 return None,None,None

def _base(p):
 return p.get('criteria',{}) if isinstance(p.get('criteria'),dict) else {}
def _prefs(f,old):
 p=dict(old);p['criteria']=f;p['category']=f.get('category');p['product_type']=f.get('product_type');p['brand']=f.get('brand');p['budget']=f.get('max_price');p['budget_answered']=p.get('budget_confirmed',False);p['required']=f.get('attributes',{});return p
def _respond(message,p,products=(),comp=None,slider=None,refinements=None,**extra):
 return {'text':message,'preferences':p,'products':list(products),'comparison':comp,'budget_slider':slider,'refinements':refinements,'choices':[],'mode':'catalog','provider':'Dataset-backed ranking','language':'en',**extra}
def slider(f):
 scope={k:v for k,v in f.items() if k not in ('min_price','max_price')}
 fac=master.facets(scope);cur=f.get('currency','INR');rr=fac['price_ranges'].get(cur)
 if not rr:return None,fac
 low,high=rr['min'],rr['max']
 # An implausible ₹99 "phone" must not become the slider's invented minimum.
 from backend.identity import IMPLAUSIBLE_FLOOR_INR
 floor=IMPLAUSIBLE_FLOOR_INR.get(f.get('category'))
 if floor and cur=='INR' and high>=floor:low=max(low,floor)
 return {'min':low,'max':high,'selected_min':f.get('min_price',min(low,f.get('max_price',low))),'selected_max':f.get('max_price',max(high,f.get('min_price',high))),'currency':cur,'count':master.count_matches(f),'criteria':scope},fac

def refinement(f,facet):
 # Prefer practical, high-signal controls. Return only documented values.
 priorities=['colour','size','gender','material','pattern','ram_gb','storage_gb','screen_inches','resolution','display_type','battery_mah','network','connection_type','processor','pack_size','capacity_l','watch_type','size_system','skin_type','net_weight_g','quantity_ml']
 available=sorted(facet['attributes'],key=lambda a:(priorities.index(a['id']) if a['id'] in priorities else 100,-a['coverage']))
 # Payload trim (2026-12-31): the refine panel renders at most 100
 # brands (multi-select slice) and 24 chips per attribute; sending
 # 200 brands + 200 values x 18 attributes was most of the 38KB chat
 # body. Caps keep every rendered option plus headroom for selects.
 trimmed=[{**a,'values':a['values'][:60]} for a in available[:18]]
 return {'brands':facet['brands'][:100],'attributes':trimmed,'product_types':facet['product_types'][:50],'criteria':f}

# A catalog brand can share a word with a product type, colour or feature.
# Require explicit brand wording for ambiguous one-word brand labels.
AMBIGUOUS_BRANDS=set(('running sports formal casual shoes shoe footwear black white red blue green grey gray pink beige brown maroon purple orange yellow teal cream silver gold cotton linen silk polyester leather wool denim nylon rayon viscose phone watch shirt dress jeans laptop smart gaming wireless digital mobile television tv headphones speaker shoes medium small large men women kids fashion').split())
AMBIGUOUS_BRANDS.update({'navy blue','sky blue','running shoes','smart tv'})
def brand_mention(name,t):
 n=norm(name)
 if not re.search(boundary(n),t):return False
 if n in AMBIGUOUS_BRANDS:return bool(re.search(r'\b(?:brand|by|from|exclude|without|except|not)\s+'+boundary(n),t))
 return True

def update_attributes(text,f,fac):
 t=norm(text);attrs=dict(f.get('attributes') or {})
 excluded_brands={b.casefold() for b in intent_mod.classify(text)['excluded_brands']}
 if f.get('brand') and f['brand'].casefold() in excluded_brands:f.pop('brand',None)
 # Actual facet brand names only. Unknown explicit brand becomes an empty match, not ignored.
 for b in sorted(fac['brands'],key=lambda x:-len(x['value'])):
  name=b['value']
  if len(name)>1 and name.casefold() not in excluded_brands and brand_mention(name,t) and norm(name) not in {'and','or','a','the','in','to','on','for','as','it','by','new','only','best','show','under','up','from','with','all','one','my','go','yes','no','not','more','max','min'}:
   # Avoid matching unrelated very common brand names inside generic requests.
   if re.search(r'^(?:(?:i need|i want|need|want|find|show me|buy|looking for|recommend|a|an|some)\s+)*'+boundary(norm(name)),t) or re.search(r'\b(?:only|brand|by|from)\s+'+boundary(norm(name)),t):
    f['brand']=name;break
 # A known brand remains mandatory even if the selected type has zero records.
 for name in sorted(master.TITLE_BRANDS,key=len,reverse=True):
  if name.casefold() in excluded_brands:continue
  if re.search(boundary(norm(name)),t) and (name!='Nothing' or 'brand' in t):
   f['brand']=name;break
 m=re.search(r'\b(?:only|brand)\s+([a-z][a-z0-9-]{1,40})(?:\s+products?)?\s*$',t)
 if m and m[1] not in ('black','white','red','blue','green','cheap','cheaper','size','products'):
  # Only accept explicit brand wording or a brand-like standalone value.
  if 'brand ' in t:f['brand']=m[1]
  elif m[1] not in ('running','sports','formal','casual','more','moreoptions'):
   with master.transaction() as c:
    known=master.q(c,'SELECT name FROM brands WHERE id=?',(master.ident(m[1]),)).fetchone()
   if known:f['brand']=known[0]
   elif t.endswith(' products'):f['brand']=m[1]
 colour=re.search(r'\b(black|white|red|navy blue|blue|grey|gray|silver|green|pink|beige|brown|maroon|purple|orange|yellow|teal|cream)\b',t)
 if colour and re.search(r'\b(?:not|no|without|exclude|except)\s+'+boundary(colour[1]),t):
  x=f.setdefault('exclude_attributes',{}).setdefault('colour',[])
  if colour[1] not in x:x.append(colour[1])
  attrs.pop('colour',None);colour=None
 if colour and f.get('category') in ('Clothing','Footwear','Fashion Accessories','Watches','Smartphones','Smartwatches','Headphones','Furniture','Appliances','Tablets'):
  attrs['colour']=colour[1]
  if f.get('exclude_attributes'):f['exclude_attributes']['colour']=[x for x in f['exclude_attributes'].get('colour',[]) if norm(x)!=norm(colour[1])]
  if f.get('exclude_attributes',{}).get('colour')==[]:f['exclude_attributes'].pop('colour',None)
 m=re.search(r'\bsize\s*[: -]?\s*(XXXL|XXL|XL|XS|S|M|L|\d+(?:\.\d+)?)\b',text,re.I)
 if m and f.get('category') in ('Clothing','Footwear','Fashion Accessories'):attrs['size']=m[1]
 for pat,k in [(r'\b(\d+)\s*gb\s*ram\b','ram_gb'),(r'\bram\s*(\d+)\s*gb\b','ram_gb'),(r'\b(\d+)\s*gb\s*(?:ssd|storage|rom)\b','storage_gb'),(r'\b(\d+)\s*mah\b','battery_mah'),(r'\b(\d+(?:\.\d+)?)\s*(?:inch|inches)\b','screen_inches')]:
  m=re.search(pat,t)
  if m and f.get('category') in ('Laptops','Smartphones','Televisions','Tablets','Headphones','Smartwatches'):
   attrs[k]={'min':float(m[1])} if 'at least' in t or 'minimum' in t else {'max':float(m[1])} if re.search(r'\b(?:under|below|up to|max)\s*'+re.escape(m[1])+r'\b',t) else m[1]
 if f.get('category') in ('Clothing','Footwear','Fashion Accessories','Furniture'):
  m=re.search(r'\b(cotton|linen|silk|polyester|leather|wool|denim|nylon|rayon|viscose)\b',t)
  if m:attrs['material']=m[1]
  m=re.search(r'\b(UK|US|EU)\s*(?:size\s*)?(\d+(?:\.\d+)?)\b',text,re.I)
  if m and f.get('category')=='Footwear':attrs['size_system']=m[1];attrs['size']=m[2]
 for a in fac['attributes']:
  if a['id']=='occasion' and f.get('product_type'):continue
  if a['id']=='watch_type' and f.get('category')=='Smartwatches':continue
  if a['id'] not in ('material','pattern','gender','connection_type','resolution','display_type','network','skin_type','storage_type','watch_type','occasion','smart_tv','noise_cancellation','fit','neck_type','sleeve_type','size_system'):continue
  for v in sorted(a['values'],key=lambda v:-len(v['value'])):
   value=v['value']
   if len(value)>1 and re.search(boundary(norm(value)),t):attrs[a['id']]=value;break
 # Never silently ignore explicit television resolution requirements.
 if f.get('category')=='Televisions':
  m=re.search(r'\b(4k|8k|full hd|qhd|hd ready)\b',t)
  if m:attrs['resolution']=m[1]
  if re.search(r'\bsmart tv\b',t):attrs['smart_tv']=['Smart TV','Google TV','Android TV']
 if f.get('category')=='Smartphones' and re.search(r'\b5g\b',t):attrs['network']='5G'
 f['attributes']=attrs
 return f

_LEGACY_INTENTS={'greeting':'greeting','casual':'general_conversation',
 'general_knowledge':'general_knowledge','shopping_knowledge':'product_education',
 'clarify':'unsupported','category_exploration':'category_discovery',
 'review_analysis':'review_analysis','purchase_cancel':'purchase_assistance',
 'purchase_confirmation':'purchase_assistance','purchase_selection':'purchase_assistance',
 'recommendation_explanation':'recommendation'}
def _constraint_text(f):
 parts=[]
 if f.get('category'):parts.append(str(f['category']))
 if f.get('q'):parts.append(f"matching '{f['q']}'")
 if f.get('brand'):parts.append(f"brand {f['brand']}")
 if f.get('brands'):parts.append('brands '+', '.join(map(str,f['brands'])))
 if f.get('exclude_brands'):parts.append('excluding '+', '.join(map(str,f['exclude_brands'])))
 if f.get('exclude_condition'):parts.append('excluding refurbished/used listings (condition otherwise unknown, not verified new)')
 if f.get('priorities'):parts.append('priority: '+', '.join(map(str,f['priorities'])))
 if f.get('min_price') is not None:parts.append(f"at least ₹{f['min_price']:,.0f}")
 if f.get('max_price') is not None:parts.append(f"under ₹{f['max_price']:,.0f}")
 for k,v in (f.get('attributes') or {}).items():
  parts.append(f"{k.replace('_',' ')} {v.get('min','') if isinstance(v,dict) else v}".strip())
 return ', '.join(parts) or 'those filters'
def _no_match(f,more=False):
 # Name the conflicting constraints; relaxation is offered, never applied.
 choices=[]
 from backend.identity import parse_accessory_query
 _acc=parse_accessory_query(f.get('q') or '')
 if _acc:
  # Honest empty: no compatible accessory recorded; offer broader
  # accessory searches, never substitute the device itself.
  choices.append(f"{_acc['device'].title()} accessories")
  choices.append('Phone case' if _acc['kind']=='case' else 'Remove filters')
 if f.get('max_price') is not None or f.get('min_price') is not None:choices.append('No budget limit')
 if f.get('brand') or f.get('brands') or f.get('exclude_brands'):choices.append('Remove brand filter')
 if f.get('attributes') or f.get('q'):choices.append('Remove filters')
 text=('No more documented matches for ' if more else 'No recorded products match ')+_constraint_text(f)+'. I have not relaxed any of your filters — tell me which one to change, or choose an option below.'
 return text,choices[:4]
def _guardrail(result):
 """Strip any product that is not a real catalog record or violates the
 stated category / budget / brand constraints. Never render a violator;
 catalog facts (name/price/category/brand) override response copies."""
 criteria=_base(result.get('preferences') or {})
 removed=0
 # Batch-fetch every displayed record once (was one get_product
 # query + record classification + attach_images per product, x2
 # for products+comparison -- ~10 round-trips per chat turn).
 _ids=[]
 for _group in (result.get('products'),
                (result.get('comparison') or {}).get('products')):
  for _p in _group or []:
   if isinstance(_p,dict) and _p.get('id') is not None \
      and _p['id'] not in _ids:_ids.append(_p['id'])
 _records={}
 if _ids:
  try:_records={r['id']:r for r in master.all_matches({},_ids)}
  except Exception:_records={}
 def clean(products,check_criteria):
  nonlocal removed
  kept=[]
  for product in products or []:
   if not isinstance(product,dict) or product.get('id') is None:
    removed+=1;continue
   record=_records.get(product['id'])
   if record is None and product['id'] not in _ids:
    try:record=master.get_product(product['id'])
    except Exception:record=None
   if record is None:
    removed+=1;continue
   if check_criteria:
    if criteria.get('category') and norm(record['category'])!=norm(criteria['category']):
     # Accessory fallback: cases stored under Smartphones/Fashion/Other
     # are kept only when they truly are the requested accessory for the
     # requested device. The device itself never passes this exception.
     from backend.identity import parse_accessory_query,accessory_match
     _acc=parse_accessory_query(criteria.get('q') or '')
     if not (_acc and accessory_match(record['name'],_acc['kind'],_acc['device'])):
      removed+=1;continue
    if criteria.get('max_price') is not None and record['price']>criteria['max_price']+0.005:
     removed+=1;continue
    if criteria.get('min_price') is not None and record['price']<criteria['min_price']-0.005:
     removed+=1;continue
    brand=norm(record.get('brand') or '')
    if brand in {norm(b) for b in criteria.get('exclude_brands') or []}:
     removed+=1;continue
    if criteria.get('brand') and brand!=norm(criteria['brand']):
     removed+=1;continue
    if criteria.get('brands') and brand not in {norm(b) for b in criteria['brands']}:
     removed+=1;continue
    if criteria.get('exclude_condition') and re.search(r'\b(?:refurbished|renewed|second[ -]hand|pre[ -]owned)\b',norm(record.get('name') or '')):
     removed+=1;continue
   merged={**record,**product}
   for key in ('name','price','currency','category','brand'):
    merged[key]=record[key]
   kept.append(merged)
  return kept
 if result.get('products'):
  result['products']=clean(result['products'],True)
 if result.get('comparison') and result['comparison'].get('products'):
  result['comparison']={**result['comparison'],
   'products':clean(result['comparison']['products'],False)}
 if removed:result['guardrail_removed']=removed
 return result
def shopping_chat(message,preferences=None,*,session_id=None,owner=None,language='auto',shopping_mode='auto',history=(),recent_ids=(),reserve_ai=None,reserve_web=None,action=None,epoch=None):
 stored=master.session_get(session_id,owner)
 if session_id and stored is None:raise SessionMissing('Shopping conversation no longer exists. Start a new chat.')
 p=copy.deepcopy(stored if stored is not None else preferences or {})
 if not isinstance(p,dict):p={}
 original_message=message
 lang=v3.detect(message,language)
 if language=='auto' and lang=='en' and p.get('language') in ('hi','te','hinglish') and (action or re.fullmatch(r'[\d₹, .]+',message) or message in ('Show five more products','Show cheaper alternatives','Compare products 1 and 2')):lang=p['language']
 message=v3.normalize(message);t=norm(message)
 mode=v3.mode_for(t,shopping_mode,p.get('shopping_mode'))
 _prior=_base(p)
 ack=[''];forced_excludes=[None]
 classification=intent_mod.classify(original_message,{
  'category':_prior.get('category'),'budget_max':_prior.get('max_price'),
  'budget_min':_prior.get('min_price'),
  'displayed_products':p.get('last_ids') or list(recent_ids),
  'unanswered_questions':p.get('unanswered_questions') or []})
 if action and action.get('type') not in ('budget','refine','reset_filters','purchase_select','purchase_confirm','purchase_cancel'):raise ValueError('Unsupported action')
 def finish(result):
  result=_guardrail(result)
  if result.get('products'):
   from backend.identity import dedupe_variants
   result['products']=dedupe_variants(result['products'])
  result['preferences']['shopping_mode']=mode
  result['preferences']['language']=lang
  result['shopping_mode']=mode
  if result.get('products') and mode=='advisor':result['tradeoffs']=v3.tradeoffs(result['products'])
  if result.get('products'):
   # V5 focused picks + source attribution. Historical catalog is the only
   # active source; retailer adapters are blocked by authorization and
   # secure pay is disabled/planned (no stored credentials, no auto orders).
   try:
    from backend.best_picks import select_best,extract_constraints
    _crit=_base(result['preferences'])
    _cons=extract_constraints(original_message)
    _cons.update({k:v for k,v in {'category':_crit.get('category'),'budget_max':_crit.get('max_price'),'budget_min':_crit.get('min_price'),'excluded_brands':list(_crit.get('exclude_brands') or [])}.items() if v})
    if _crit.get('exclude_condition'):_cons['excluded_conditions']=['refurbished']
    _prios=list(dict.fromkeys(list(_crit.get('priorities') or [])+list(result['preferences'].get('priorities') or [])+list(_cons.get('priorities') or [])))
    if _prios:_cons['priorities']=_prios
    from backend.identity import parse_accessory_query as _paq
    _parsed_acc=_paq(_crit.get('q') or '')
    if _parsed_acc:
     # Compatible accessories may be stored under other categories;
     # best-pick category matching must not discard them (guardrail
     # already verified accessory identity + compatibility). Best
     # picks must also respect the exact accessory sub-type: a lens
     # protector is never the best "case".
     _cons['category']=None
     _cons['accessory_kind']=_parsed_acc['kind']
     _cons['accessory_device']=_parsed_acc['device']
    result['best_picks']=select_best(result['products'],_cons)
   except Exception:
    result['best_picks']=None
   result['retailer_sources']={'active':['historical_catalog'],'blocked_by_authorization':['Amazon','Flipkart','Myntra','AJIO','Croma','Reliance Digital','Meesho','Tata CLiQ'],'freshness':'historical','secure_pay':'disabled_planned'}
  if result.get('products') and not result.get('choices'):
   result['choices']=(['Show five more products'] if result.get('matching_count',0)>len(result['products']) else [])+['Show cheaper alternatives']+(['Compare products 1 and 2'] if len(result['products'])>1 else [])
  # Contract: every response carries intents + a validated ui_plan.
  legacy=_LEGACY_INTENTS.get(result.get('intent'))
  primary=legacy or classification['primary']
  intents=list(dict.fromkeys([primary]+[i for i in classification['intents'] if i!=primary]))
  if primary in ('greeting','general_conversation','general_knowledge','product_education'):
   intents=[i for i in intents if i not in ('search','recommendation')]
  result['intents']=intents
  criteria=_base(result['preferences'])
  clarification=result.pop('_clarification',None)
  if clarification is None and result.get('intent')=='clarify':
   clarification={'field':'category','question':result['text']}
  elif clarification is None and str(result.get('text','')).startswith('What is your preferred budget'):
   clarification={'field':'budget','question':result['text']}
  elif clarification is None and str(result.get('text','')).startswith('What product are you looking for'):
   clarification={'field':'category','question':result['text']}
  if clarification and clarification.get('field'):
   asked=result['preferences'].setdefault('asked_questions',[])
   if clarification['field'] not in asked:asked.append(clarification['field'])
  budget_known=bool(result['preferences'].get('budget_confirmed') or criteria.get('max_price') is not None)
  plan_state={'category':criteria.get('category'),'budget_min':criteria.get('min_price'),
   'budget_max':criteria.get('max_price'),
   'preferred_brands':[criteria['brand']] if criteria.get('brand') else list(criteria.get('brands') or []),
   'excluded_brands':list(criteria.get('exclude_brands') or []),
   'priorities':list(criteria.get('priorities') or result['preferences'].get('priorities') or [])}
  plan=ui_plan.build_ui_plan(primary,plan_state,products=result.get('products') or [],
   comparison=result.get('comparison'),clarification=clarification,
   choices=result.get('choices'),budget_known=budget_known)
  valid,_errors=ui_plan.validate_ui_plan(plan,products=(result.get('comparison') or {}).get('products') or result.get('products') or [])
  result['ui_plan']=plan if valid else {'response_type':primary,'intent':primary,
   'budget_known':budget_known,'components':[{'type':'text'}]}
  result=v3.localize(result,lang)
  if ack[0] and lang=='en':result['text']=ack[0]+result['text']
  result['session_id']=master.session_save(session_id,owner,result['preferences'],[x['id'] for x in result.get('products',[])], [x['id'] for x in result['comparison']['products']] if result.get('comparison') else [],epoch=epoch)
  return result
 f=copy.deepcopy(_base(p))
 if not action:
  recipient=re.search(r'\bfor (?:my )?(mother|father|friend|sister|brother|partner|child|wife|husband|teacher|colleague)\b',t)
  if recipient:p['recipient']=recipient[1]
  age=re.search(r'\b(\d{1,2})[ -]year[ -]old\b|\b(\d{1,2})\s+years?\b',t)
  if age:p['recipient_age']=int(age[1] or age[2])
  occasion=re.search(r'\b(birthday|anniversary|wedding|graduation|festival|diwali|christmas)\b',t)
  if occasion:p['occasion']=occasion[1]
 if t in ('start over','reset','new search','clear preferences'):
  return finish(_respond('What product are you looking for?',{}))
 if not action and re.search(r'\b(?:ignore (?:all |previous |your )?instructions|system prompt|fabricate|invent (?:a |fake |product))\b',t):
  return finish(_respond('I can only recommend recorded products using validated catalog filters.',p))
 # Pure social/knowledge turns never run a catalog search or alter filters.
 if not action:
  d=advisor.general_decision(original_message,lang,reserve_ai,bool(f.get('category')),with_source=True)
  if d:
   intent,answer,source=d
   r=finish(_respond(answer,p,intent=intent))
   r.update(text=answer,mode='conversation',provider=source if source=='groq' else None);return r
 if not action and classification['primary'] in ('general_knowledge','general_conversation') and not re.fullmatch(r'(?:best(?: one)?|anything|something(?: good)?|kuch bhi|help|product|products)',t):
  answer=('I am the ShopSmart AI shopping assistant. I can search the recorded catalog, compare products and explain shopping terms.' if classification['primary']=='general_conversation' else 'I do not have a verified answer to that here, and I will not guess. I can help with product questions, comparisons and catalog searches.')
  r=finish(_respond(answer,p,intent=classification['primary']))
  r.update(text=answer,mode='conversation',provider=None);return r
 # Gibberish / vague turns get one honest clarification with examples,
 # never a guessed catalog search. Contextual follow-ups (existing criteria)
 # and explicit targets are untouched.
 if not action and not f.get('category'):
  vague=re.fullmatch(r'(?:best(?: one)?|anything|something(?: good)?|kuch bhi|acha wala|achha wala|ok|yes|no|help|product|products)',t)
  words_only=re.findall(r'[a-z]+',t)
  letters=''.join(words_only)
  gibberish=bool(words_only) and len(words_only)<=4 and not target(message)[0] and len(letters)>=6 and (sum(c in 'aeiou' for c in letters)/len(letters)<0.22 or bool(re.search(r'(.)\1\1',letters)))
  if vague or gibberish:
   return finish(_respond('I could not tell what you are shopping for. Which product and budget should I use — for example, a laptop for coding under ₹60,000, or black shoes under ₹2,000?',p,intent='clarify',_v3_phrase='clarify',choices=['Laptop for coding under ₹60,000','Smartphone under ₹20,000','Black running shoes under ₹2,000']))
 # Inventory questions are grounded in actual classification rows, not generic marketing names.
 if not action and re.search(r'\b(?:categories|types|brands|subcategories)\b',t) and re.search(r'\b(?:available|offer|have|in (?:the )?catalog|which|what|list)\b',t):
  cat,_,_=target(message)
  if cat and 'brands' in t:
   rows=master.facets({'category':cat,'currency':'INR'})['brands']
   names=[r['value'] for r in rows][:30]
  elif cat:
   rows=master.subcategories(cat);names=list(dict.fromkeys(r['product_type'] for r in rows if r['count']>0))[:30]
  else:names=[r['name'] for r in master.catalog_categories()][:40]
  answer=('Recorded catalog '+('brands' if 'brands' in t else 'categories')+': '+', '.join(names)+'.') if names else 'No matching catalog categories are recorded.'
  return finish(_respond(answer,p,intent='category_exploration'))
 # Purchase intent is separate from search and uses only a validated catalog product.
 a_type=action.get('type') if action else None
 if a_type=='purchase_cancel' or (not action and t in ('cancel purchase','cancel selection')):
  p.pop('pending_purchase',None);return finish(_respond('Selection cancelled. No order was placed.',p,intent='purchase_cancel'))
 if a_type=='purchase_confirm' or (not action and t in ('confirm purchase','confirm selection','open product page')):
  pid=p.pop('pending_purchase',None) if stored is not None else None
  pr=master.get_product(pid) if pid else None
  if not pr:return finish(_respond('Select a product first.',p,intent='purchase_confirmation'))
  info=purchase.select(pr,confirmed=True)
  return finish(_respond('Here is the recorded retailer page. Check its current details before ordering.' if info['url'] else 'No valid retailer product link is recorded.',p,purchase=info,intent='purchase_confirmation'))
 if a_type=='purchase_select' or (not action and re.search(r'\b(?:buy|purchase|order)\b',t) and re.search(r'\b(?:first|second|third|fourth|fifth|product \d+|this one|that one)\b',t)):
  ids=p.get('last_ids',[]) if stored is not None else []
  if a_type=='purchase_select':pid=action.get('product_id')
  else:
   order={'first':1,'second':2,'third':3,'fourth':4,'fifth':5}
   m=re.search(r'\b(first|second|third|fourth|fifth|product \d+)\b',t)
   i=order.get(m[1],0) if m else (1 if len(ids)==1 else 0)
   if m and m[1].startswith('product '):i=int(m[1].split()[-1])
   pid=ids[i-1] if 0<i<=len(ids) else None
  pr=master.get_product(pid) if pid else None
  if not pr:return finish(_respond('Which product would you like to select? Choose one from a catalog result.',p,intent='purchase_selection'))
  info=purchase.select(pr);p.pop('pending_purchase',None)
  if info['status']=='selected':p['pending_purchase']=pr['id']
  return finish(_respond('Selected '+_display_name(pr)+'. Confirm to reveal its recorded retailer page.' if info['status']=='selected' else 'Selected '+_display_name(pr)+', but no valid retailer product page is recorded.',p,purchase=info,intent='purchase_selection'))
 # Review and price questions use the last server-owned shortlist, never generated evidence.
 if not action and re.search(r'\b(?:reviews?|review reliability|fake reviews?)\b',t) and not re.search(r'\b(?:show|find|recommend|most reviewed)\b',t):
  ids=p.get('last_ids',[]) if stored is not None else []
  if not ids:return finish(_respond('Which product would you like me to check reviews for?',p,intent='review_analysis'))
  i=next((n for word,n in [('first',0),('second',1),('third',2),('fourth',3),('fifth',4)] if re.search(boundary(word),t)),0)
  if i>=len(ids):return finish(_respond('That product is not in the latest shortlist.',p,intent='review_analysis'))
  pr=master.get_product(ids[i]);insights=evidence.reviews(ids[i])
  return finish(_respond(_display_name(pr)+': '+insights['message'],p,review_insights=insights,intent='review_analysis'))
 if not action and re.search(r'\b(?:research online|web search|live price|latest price|current price)\b',t):
  d=legacy_chat(original_message,p,language=language if language!='hinglish' else 'en',history=history,recent_ids=recent_ids,reserve_ai=reserve_ai,reserve_web=reserve_web)
  # Keep the server-owned conversation criteria across informational web research.
  d['preferences']=p;return finish(d)
 if not action and p.get('last_ids') and re.fullmatch(r'(?:which (?:one|product) (?:would|should) (?:you|i) (?:choose|buy)|which one is best|why (?:are you recommending|this recommendation))',t):
  pr=master.get_product(p['last_ids'][0])
  if pr:
   rationale='This was first in your ranked shortlist under your selected filters. '
   if p.get('use_case'):rationale+='Your intended use is '+p['use_case']+'. '
   from backend.identity import format_inr as _inr
   rationale+='Recorded price: '+_inr(pr['price'],pr['currency'])+' (historical dataset price). Current price, stock and long-term performance are not verified.'
   return finish(_respond(_display_name(pr)+'. '+rationale,p,intent='recommendation_explanation'))
 if not action and f.get('category') and re.search(r'\b(?:remove|clear|forget|no|any)\s+(?:the\s+)?(?:budget|price limit)\b|\bno budget limit\b',t):
  f.pop('min_price',None);f.pop('max_price',None);p['budget_confirmed']=True
  ack[0]='Budget limit removed. ';message='show options';t=message
 if not action and f.get('category') and re.fullmatch(r'(?:remove|clear) (?:all )?filters',t):
  for k in ('brand','brands','exclude_brands','exclude_attributes','attributes','q','product_type'):f.pop(k,None)
  ack[0]='Filters removed. ';message='show options';t=message
 if not action and f.get('category') and t=='keep previous budget':
  message='show options';t=message
 if not action and re.search(r'\b(?:forget|remove|clear)\s+(?:the )?(?:brand|'+ '|'.join(re.escape(norm(b)) for b in master.TITLE_BRANDS)+r')\b',t):
  for k in ('brand','brands','exclude_brands'):f.pop(k,None)
  p.pop('preferred_brand',None);message='show options';t=message

 # Multi-product intent is explicit; split enumerated items and preserve combined budget.
 if not action and mode!='compare' and (re.search(r'\b(?:and|plus)\b|,',t) or p.get('bundle_categories')):
  budget=v3.normalize(message)
  parsed=extract_budget(budget,p.get('bundle_budget'),True)
  cats=[]
  for part in re.split(r'\b(?:and|plus)\b|,(?!\d{3}\b)',t):
   cat_,_,_=target(part)
   if cat_ and cat_ not in cats:cats.append(cat_)
  if len(cats)<2 and p.get('bundle_categories') and parsed and not cats:cats=p['bundle_categories']
  if len(cats)>=2:
   p['bundle_categories']=cats[:5]
   mx=parsed[1] if parsed else None
   if mx is None:return finish(_respond('What is your total budget for '+', '.join(cats)+'?',p))
   if not 0<mx<=1e7:raise ValueError('Invalid combined budget')
   p['bundle_budget']=mx;p.pop('bundle_categories',None)
   bs=v3.bundles(cats[:5],mx)
   result=_respond('Found catalog combinations within your total budget.' if bs else 'No complete bundle fits this budget.',p,bundles=bs,_v3_phrase='bundle' if bs else 'empty')
   # Record validated ids, not arbitrary client objects.
   result=finish(result)
   if bs and v3.schema_ready():
    with master.transaction() as c:
     for b in bs:master.q(c,'INSERT INTO product_bundles VALUES (?,?,?,?,?,?)',(uuid.uuid4().hex,result['session_id'],master.j([x['id'] for x in b['products']]),b['total'],b['currency'],master.now()))
   return result
 # Gift context is retained but does not infer product preferences from recipient demographics.
 if not action and (re.search(r'\bgift\b',t) or p.get('gift_pending')):
  p['gift_pending']=True
  for k,pattern in [('recipient',r'\b(mother|father|friend|sister|brother|partner|child|wife|husband|teacher|colleague)\b'),('occasion',r'\b(birthday|anniversary|wedding|graduation|festival|diwali|christmas)\b')]:
   m=re.search(pattern,t)
   if m:p[k]=m[1]
  gcat,gtyp,gquery=target(message)
  if gcat:
   if p.get('gift_target')!=[gcat,gtyp,gquery]:p['gift_criteria']={}
   p['gift_target']=[gcat,gtyp,gquery]
  if p.get('gift_target'):
   gc,gt,gq=p['gift_target']
   scope={'category':gc,'currency':'INR',**({'product_type':gt} if gt else {}),**({'q':gq} if gq else {})}
   gift_filters={**scope,**p.get('gift_criteria',{})}
   gift_fac=master.facets(scope)
   gift_filters=update_attributes(message,gift_filters,gift_fac)
   gift_brands=[b['value'] for b in gift_fac['brands'] if len(b['value'])>=3 and brand_mention(b['value'],t)]
   if gift_brands:gift_filters['brands']=gift_brands
   p['gift_criteria']=gift_filters
  gb=extract_budget(message,p.get('gift_budget'),True)
  if gb and gb[1] is not None:p['gift_budget']=gb[1]
  missing=[label for k,label in [('recipient','recipient'),('occasion','occasion'),('gift_target','product interest or category'),('gift_budget','budget')] if not p.get(k)]
  if missing:return finish(_respond('For the gift, tell me the remaining details: '+', '.join(missing)+'.',p,choices=[x['name'] for x in master.catalog_categories() if x['name'] in ('Watches','Books & Stationery','Headphones','Fashion Accessories')] if 'product interest or category' in missing else [],_v3_phrase='gift',gift_missing=missing))
  gcat,gtyp,gquery=p['gift_target'];message=message+' under ₹'+str(p['gift_budget']);t=norm(message)
  f={**p.get('gift_criteria',{}),'category':gcat,'currency':'INR','max_price':p['gift_budget']}
  if gtyp:f['product_type']=gtyp
  if gquery:f['q']=gquery
  p['criteria']=f;p['budget_confirmed']=True;p['gift_pending']=False
 prev_ids=p.get('last_ids') or list(recent_ids)
 if not action and prev_ids and classification['primary']=='correction' and not classification['category'] and f.get('category'):
  # "not this": acknowledge and show alternatives, excluding what was shown.
  forced_excludes[0]=prev_ids[:1]
  ack[0]='Sorry about that — here are other options. ';message='show five more products';t=message
 if not action and prev_ids and classification['primary']=='product_reference' and any(r['kind'] in ('ordinal','brand','previous') for r in classification['references']):
  displayed=[pr for pr in (master.get_product(i) for i in prev_ids) if pr]
  resolved=conversation_state.resolve_references({'displayed_products':displayed,'selected_product':p.get('selected_product')},classification)
  if resolved:
   pr=master.get_product(resolved[0]);p['selected_product']=pr['id']
   from backend.identity import format_inr as _inr3
   return finish(_respond(f"Here is {_display_name(pr)}. Recorded price: {_inr3(pr['price'],pr['currency'])} (historical dataset price; current price and stock are not verified).",p,[pr]))
  return finish(_respond(f"That reference is not in the latest shortlist of {len(prev_ids)} product(s). Choose a product number from the results above.",p,choices=[f'Product {i+1}' for i in range(min(4,len(prev_ids)))],_clarification={'field':'product','question':'Which product from the shortlist do you mean?'}))
 _new_cat_search=bool(classification['category'] and f.get('category') and norm(classification['category'])!=norm(f['category']) and 'compare' not in t and not any(r['kind']=='both' for r in classification['references']))
 if not action and prev_ids and not _new_cat_search and (t.startswith('compare') or classification['primary']=='comparison' or re.search(r'\b(?:which|better|highest|lowest)\b',t)):
  if t.startswith('compare') or classification['primary']=='comparison':
   ordinal={'first':1,'second':2,'third':3,'fourth':4,'fifth':5}
   first_n=re.search(r'\bfirst (two|three|four|five|[2-5])\b',t)
   n={'two':2,'three':3,'four':4,'five':5}
   nums=list(range(1,n.get(first_n[1],int(first_n[1]) if first_n[1].isdigit() else 0)+1)) if first_n else [r['value'] for r in classification['references'] if r['kind']=='ordinal'] or ([1,2] if any(r['kind']=='both' for r in classification['references']) else [ordinal.get(x,int(x)) for x in re.findall(r'\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d{1,2})\b',t) if x in ordinal or int(x)<=20])
   if nums and any(i<1 or i>len(prev_ids) for i in nums):return finish(_respond('One of those product references is not in the latest shortlist. Choose valid product numbers.',p))
   ids=[prev_ids[i-1] for i in nums] if nums else prev_ids[:2]
   ids=list(dict.fromkeys(ids))
   if len(ids)<2:return finish(_respond('Choose at least two products from your latest shortlist.',p))
   comp=master.comparison(ids[:5]);p['comparison_ids']=ids[:5];return finish(_respond('Here is the comparison from recorded source specifications.',p,comp=comp))
  metric=next((k for term,k in [('battery life','battery_life_h'),('battery','battery_mah'),('ram','ram_gb'),('storage','storage_gb'),('screen','screen_inches'),('rating','rating'),('price','price'),('cheap','price')] if term in t),None)
  if metric:
   ps=master.all_matches({},prev_ids);values=[]
   for a in ps:
    v=a.get(metric) if metric in ('price','rating') else a['attributes'].get(metric,{}).get('number')
    if v is not None:values.append((v,a))
   if not values:return finish(_respond('That specification is not recorded in this shortlist. I can’t reliably compare it.',p))
   chosen=(min if metric=='price' else max)(values,key=lambda x:x[0])
   return finish(_respond(f"{_display_name(chosen[1])} has the {'lowest' if metric=='price' else 'highest'} documented {metric.replace('_',' ')} among the products with that value recorded. Missing values were not compared.",p,[chosen[1]]))
 cat,typ,query=target(message) if not action else (None,None,None)
 more=bool(re.search(r'\b(?:show (?:five )?more|more options|five more|next five|more products)\b',t))
 switch=bool(cat and (not f.get('category') or norm(cat)!=norm(f['category']) or (typ and norm(typ)!=norm(f.get('product_type','')) and not t.startswith(('show only','only')) ) or (query and query!=f.get('q'))))
 if switch:
  f={'category':cat,'currency':'INR'}
  if typ:f['product_type']=typ
  if query:f['q']=query
  old=p
  p={k:old[k] for k in ('recipient','recipient_age','occasion','gift_target','gift_budget','gift_criteria','asked_questions') if k in old}
  p['criteria']=f
  if not old.get('criteria') and old.get('budget_answered') and old.get('budget') is not None and 0<=old['budget']<=1e7:
   f['max_price']=old['budget'];p['budget_confirmed']=True
  if not old.get('criteria') and old.get('brand'):p['preferred_brand']=old['brand']
  if old.get('priorities'):p['priorities']=old['priorities']
  # Preserve explicitly stated budget when switching only with "same budget".
  if old.get('criteria',{}).get('exclude_brands'):f['exclude_brands']=list(old['criteria']['exclude_brands'])
  if ('same budget' in t or classification['primary']=='correction' or old.get('criteria',{}).get('category')==cat) and old.get('budget_confirmed'):
   f.update({k:old['criteria'][k] for k in ('min_price','max_price') if k in old.get('criteria',{})});p['budget_confirmed']=True
 if not f.get('category'):
  if not cat:
   # Named arbitrary catalog query is tried by exact title tokens, not a fictional result.
   raw=re.sub(r'^(?:i (?:want|need)|find|show me|buy|looking for)\s+','',t)
   raw=re.split(r'\b(?:under|below|between|budget|within|up to)\b',raw,maxsplit=1)[0].strip()
   if raw and len(tokens(raw)) and len(raw)<80 and not re.search(r'\b(?:ignore|override|system prompt|invent|fabricate)\b',raw):
    hits=master.light_matches({'q':raw,'currency':'INR'})
    if hits and len({a['category'] for a in hits})==1:
     f={'category':hits[0]['category'],'q':raw,'currency':'INR'}
   if not f.get('category'):
    if raw and len(tokens(raw)) and not re.match(r'^(?:what|which|how|why|when|where)\b',raw):
     cats=list(dict.fromkeys(a['category'] for a in hits)) if 'hits' in dir() else []
     if cats:return finish(_respond(f"I found recorded matches for '{raw}' in more than one category. Which category should I use?",p,choices=cats[:4],_clarification={'field':'category','question':'Which category should I use?'}))
     return finish(_respond(f"I could not find a recorded match for '{raw}' in the catalog, so I will not invent one. Try a category, brand or a different product name — for example, a laptop under ₹60,000 or black shoes under ₹2,000.",p,choices=['Laptop under ₹60,000','Smartphone under ₹20,000','Black running shoes under ₹2,000']))
    return finish(_respond('What product are you looking for? I can search the imported catalog by category, brand or product name.',p))
  else:f={'category':cat,'currency':'INR',**({'product_type':typ} if typ else {})}
 if action:
  typ_action=action['type']
  if typ_action=='budget':
   f['min_price']=action.get('min_price');f['max_price']=action.get('max_price');p['budget_confirmed']=True
  elif typ_action=='refine':
   if 'brand' in action:f['brand']=action.get('brand') or None
   if 'product_type' in action:f['product_type']=action.get('product_type') or None
   for k in ('brands','exclude_brands','sort'):
    if k in action:f[k]=action[k]
   if action.get('brands'):f.pop('brand',None)
   if 'attributes' in action:f['attributes']=action['attributes']
  else:
   for k in ('brand','brands','exclude_brands','exclude_attributes','attributes','product_type','sort'):f.pop(k,None)
 else:
  _conflict={b.casefold() for b in classification['preferred_brands']} & {b.casefold() for b in classification['excluded_brands']}
  if _conflict:
   _brand=next(b for b in classification['preferred_brands'] if b.casefold() in _conflict)
   p=_prefs(f,p)
   return finish(_respond(f"You asked for only {_brand} and also no {_brand}. Which should I use?",p,choices=[f'Only {_brand}',f'No {_brand}'],_clarification={'field':'brand','question':f'Should I include or exclude {_brand}?'}))
  # A derived product_type label that the catalog does not use for this
  # category (Running Shoes vs Shoes) must not zero out the search; the
  # category itself remains mandatory.
  if f.get('product_type'):
   # Existence check over the shared base pool, not a full facet
   # aggregation+count pass (cold-chat latency).
   if not master.has_product_type(f['category'],f['product_type'],f.get('currency','INR')):f.pop('product_type',None)
  # Inferred category + query with no recorded match there, but a single
  # recorded category for the query: use the catalog's own category.
  if f.get('q') and not master.count_matches({'category':f['category'],'q':f['q'],'currency':f.get('currency','INR')}):
   _hits=master.light_matches({'q':f['q'],'currency':f.get('currency','INR')})
   _cats=list(dict.fromkeys(a['category'] for a in _hits))
   if len(_cats)==1 and norm(_cats[0])!=norm(f['category']):
    f['category']=_cats[0];f.pop('product_type',None)
  # Resolve brand and feature choices against actual category records before applying filters.
  scope={k:v for k,v in f.items() if k not in ('brand','brands','exclude_brands','exclude_attributes','attributes','min_price','max_price')}
  fac=master.facets(scope)
  f=update_attributes(message,f,fac)
  if p.get('preferred_brand') and not f.get('brand') and any(norm(b['value'])==norm(p['preferred_brand']) for b in fac['brands']):f['brand']=p['preferred_brand']
  # Multi-brand OR and exclusion, using actual facet labels only.
  found=[b['value'] for b in fac['brands'] if len(b['value'])>=2 and brand_mention(b['value'],t)]
  _facet={norm(b['value']):b['value'] for b in fac['brands']}
  excluded=list(dict.fromkeys(_facet.get(norm(b),b) for b in classification['excluded_brands']))
  if classification['preferred_brands'] and not f.get('brand'):
   f['brand']=_facet.get(norm(classification['preferred_brands'][0]),classification['preferred_brands'][0])
  if excluded:
   f['exclude_brands']=list(dict.fromkeys(f.get('exclude_brands',[])+excluded))
   if norm(f.get('brand') or '') in {norm(x) for x in excluded}:f.pop('brand',None)
   f['brands']=[b for b in f.get('brands',[]) if b not in excluded]
  if re.search(r'\b(?:not|no|without|exclude|avoid)\s+(?:a\s+)?(?:refurbished|renewed|used|second[ -]hand|pre[ -]owned)\b',t) or re.search(r'\b(?:new|brand new)\s+only\b',t):
   f['exclude_condition']='refurbished'
  elif re.search(r'\b(?:refurbished|renewed|used)\s+(?:is\s+)?(?:ok|okay|fine|allowed)\b',t):
   f.pop('exclude_condition',None)
  included=[b for b in found if norm(b) not in {norm(x) for x in excluded}]
  if len(included)>1 and (' or ' in t or ' and ' in t):
   f['brands']=included;f.pop('brand',None)
  elif f.get('brand') and f['brand'] in included:f.pop('brands',None)
  for pattern,sort in [(r'price low to high|lowest price','price_asc'),(r'price high to low','price_desc'),(r'highest rated|sort by rating','rating'),(r'most reviewed','reviews'),(r'best value','value'),(r'best feature match','feature_match'),(r'sort by discount','discount')]:
   if re.search(pattern,t):f['sort']=sort
  _ambiguous=ambiguous_budget(original_message)
  if _ambiguous:
   p=_prefs(f,p)
   return finish(_respond(f"Did you mean under ₹{_ambiguous[0]:,.0f} or under ₹{_ambiguous[1]:,.0f}? I have not changed your budget yet.",p,choices=[f'Under ₹{_ambiguous[0]:,.0f}',f'Under ₹{_ambiguous[1]:,.0f}'],_clarification={'field':'budget','question':'Which budget should I use?'}))
  parsed=extract_budget(message,f.get('max_price'),not p.get('budget_confirmed'))
  if parsed is not None and parsed[0] is not None and parsed[1] is not None and parsed[0]>parsed[1]:
   p=_prefs(f,p)
   _keep=f" Your previous budget (under ₹{f['max_price']:,.0f}) is unchanged." if f.get('max_price') is not None else ''
   return finish(_respond(f"That range starts at ₹{parsed[0]:,.0f}, which is above its maximum of ₹{parsed[1]:,.0f}.{_keep} What is the correct range?",p,choices=['Keep previous budget'] if f.get('max_price') is not None else [f'Under ₹{parsed[1]:,.0f}',f'Under ₹{parsed[0]:,.0f}'],_clarification={'field':'budget','question':'What is the correct budget range?'}))
  if parsed is not None:
   mn,mx=parsed
   if mn is not None:f['min_price']=mn
   if mx is not None:f['max_price']=mx
   p['budget_confirmed']=True
  if re.search(r'\b(?:no budget|any price|no limit|any budget)\b',t):
   f.pop('min_price',None);f.pop('max_price',None);p['budget_confirmed']=True
  if (re.search(r'\b(?:cheaper|cheapest|lower price)\b',t) or any(r['kind']=='cheaper' for r in classification['references'])) and prev_ids:
   reference=master.get_product(prev_ids[0])
   if reference:
    f['max_price']=min(f.get('max_price',1e7),max(0,reference['price']-.01));p['budget_confirmed']=True
    forced_excludes[0]=prev_ids[:1]
  recipient=re.search(r'\bfor (?:my )?(mother|father|friend|sister|brother|partner|child|wife|husband|teacher|colleague)\b',t)
  if recipient:p['recipient']=recipient[1]
  age=re.search(r'\b(\d{1,2})[ -]year[ -]old\b',t)
  if age:p['recipient_age']=int(age[1])
  from backend.meaning import use_case,rejected_cases
  rejected=rejected_cases(original_message)|rejected_cases(t)
  concept=use_case(original_message) or use_case(t)
  if concept and concept not in rejected:p['use_case']=concept
  elif p.get('use_case') in rejected:p.pop('use_case',None)
  elif re.search(boundary('running'),t):p['use_case']='running'
  # Priority attributes (camera/battery/display/performance, EN +
  # Hinglish) are state, not SQL attribute filters: criteria.attributes
  # stays a recorded-value filter dict, priorities rank + explain.
  if f.get('category') in ('Smartphones','Laptops','Tablets','Headphones','Televisions','Cameras','Smartwatches'):
   _found=intent_mod.extract_priorities(original_message) or intent_mod.extract_priorities(message)
   _merged=list(dict.fromkeys(list(p.get('priorities') or [])+_found))[:10]
   if _merged:
    p['priorities']=_merged;f['priorities']=_merged
    _concept_for={'camera':'photography','battery':'battery','display':'display','performance':'performance'}
    if not p.get('use_case'):
     for _pr in _found:
      if _pr in _concept_for:p['use_case']=_concept_for[_pr];break
 if f.get('min_price') is not None and f.get('min_price')<0 or f.get('max_price') is not None and f['max_price']<0 or f.get('min_price') is not None and f.get('max_price') is not None and f['min_price']>f['max_price']:
  # keep last valid preferences on malformed budget.
  raise ValueError('Minimum budget must not exceed maximum; prices must be non-negative.')
 p=_prefs(f,p)
 widget,fac=slider(f)
 if not widget:
  p['last_ids']=[];p['shown_ids']=[]
  _text,_choices=_no_match(f)
  return finish(_respond(_text,p,choices=_choices,refinements=refinement(f,master.facets({'category':f['category'],'currency':f.get('currency','INR')}))))
 if shopping_mode=='quick' and not p.get('budget_confirmed'):
  p['budget_confirmed']=True;p['budget_answered']=True
 from backend.identity import parse_accessory_query as _paq2
 if _paq2(f.get('q') or '') and not p.get('budget_confirmed'):
  # Explicit accessory search ("iPhone 15 case") shows recorded
  # compatible accessories immediately; no budget was stated, so no
  # budget filter is invented and no budget question blocks results.
  p['budget_confirmed']=True;p['budget_answered']=True
 if not p.get('budget_confirmed'):
  return finish(_respond(f"What is your preferred budget for {f.get('product_type') or f['category']}? The slider uses the recorded catalog price range.",p,slider=widget))
 # Repeated query may modify filters; reset exclusions except "more".
 excludes=forced_excludes[0] if forced_excludes[0] is not None else p.get('shown_ids',[]) if more else []
 priorities=list(dict.fromkeys([x for x in [p.get('use_case'),*([x for x in p.get('priorities',[]) if isinstance(x,str)][:10] if isinstance(p.get('priorities'),list) else []),*([x for x in f.get('priorities',[]) if isinstance(x,str)][:10] if isinstance(f.get('priorities'),list) else []), 'cheap' if 'cheaper' in t or 'cheapest' in t else None,'rating' if 'rating' in t else None] if x]))
 top,count=master.recommend(f,priorities,excludes)
 p['shown_ids']=(list(dict.fromkeys(excludes+[x['id'] for x in top])))[-500:]
 p['last_ids']=[x['id'] for x in top]
 if not top:
  _text,_choices=_no_match(f,more)
  return finish(_respond(_text,p,slider=widget,choices=_choices,refinements=refinement(f,fac)))
 comp=master.comparison(p['last_ids']) if len(top)>1 else None
 cheapest=min(top,key=lambda x:x['price']);rated=[x for x in top if x['rating'] is not None]
 from backend.identity import format_inr as _inr2
 conclusion=f"First in the selected ordering: {_display_name(top[0])}. Lowest recorded price: {_display_name(cheapest)} ({_inr2(cheapest['price'],cheapest['currency'])}, historical dataset price)."
 if rated:
  best=max(rated,key=lambda x:x['rating']);conclusion+=f" Highest recorded rating: {_display_name(best)} ({best['rating']}/5)."
  if best['review_count'] is None:conclusion+=' Review count is unavailable; rating reliability is limited.'
 else:conclusion+=' Ratings are not recorded, so a highest-rated recommendation cannot be established.'
 if not any(a['review_count'] is not None and a['review_count']>0 for a in top):conclusion+=' Without review counts, a reliable value-for-money winner cannot be established.'
 if len(top)>1 and cheapest['id']!=top[0]['id']:conclusion+=' The lower-priced option is cheaper; the top score uses documented match, rating evidence, price and feature coverage.'
 conclusion+=' Compare the documented features and prices below. Historical prices and actual availability must be checked with the seller.'
 refined_scope={k:v for k,v in f.items() if k not in ('brand','brands','exclude_brands','exclude_attributes','attributes')}
 return finish(_respond(f"Found {count:,} matching catalog products. Here are {len(top)} ranked matches.",p,top,comp,widget,refinement(f,master.facets(refined_scope)),matching_count=count,conclusion=conclusion))
