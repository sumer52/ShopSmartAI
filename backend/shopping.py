"""Session-based shopping conversation. Models cannot invent catalog facts."""
import copy,re,uuid
from backend import master
from backend.taxonomy import RULES,norm
from backend.assistant import chat as legacy_chat
from backend.product_search import tokens

CATEGORY_ALIASES={'phone':'Smartphones','phones':'Smartphones','mobile':'Smartphones','mobiles':'Smartphones','smartphone':'Smartphones','smartphones':'Smartphones','laptop':'Laptops','laptops':'Laptops','computer':'Laptops','computers':'Laptops','tv':'Televisions','tvs':'Televisions','television':'Televisions','televisions':'Televisions','headphone':'Headphones','headphones':'Headphones','earphone':'Headphones','earphones':'Headphones','earbuds':'Headphones','shoes':'Footwear','shoe':'Footwear','footwear':'Footwear','clothes':'Clothing','clothing':'Clothing','fashion':'Clothing','accessories':'Fashion Accessories','watches':'Watches','watch':'Watches','smartwatch':'Smartwatches','smartwatches':'Smartwatches','home appliances':'Appliances','appliance':'Appliances','appliances':'Appliances','beauty':'Beauty & Personal Care','skincare':'Beauty & Personal Care','grocery':'Groceries','groceries':'Groceries','furniture':'Furniture','tablets':'Tablets','tablet':'Tablets','camera':'Cameras','cameras':'Cameras','sports':'Sports & Fitness','toys':'Toys & Games','books':'Books & Stationery','stationery':'Books & Stationery','electronics':'Other Electronics'}
def boundary(phrase):return r'(?<!\w)'+re.escape(phrase)+r'(?!\w)'
def budget_number(s):
 s=s.lower().replace(',','').strip()
 m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(k|lakh|lac|thousand)?',s)
 if not m:return None
 return float(m[1])*{'k':1000,'thousand':1000,'lakh':100000,'lac':100000,None:1}[m[2]]
AMOUNT=r'(?:₹\s*|rs\.?\s*|inr\s*)?(\d[\d,]*(?:\.\d+)?\s*(?:k\b|lakh\b|lac\b|thousand\b)?)'
def extract_budget(text,previous,awaiting=False):
 t=norm(text)
 m=re.search(r'(?:increase|raise|extend|add|decrease|reduce|lower|cut)\s+(?:my\s+)?budget\s+by\s*'+AMOUNT,t)
 if m and previous is not None:
  n=budget_number(m[1]);return (None,previous+(-n if t.startswith(('decrease','reduce','lower','cut')) else n))
 m=re.search(r'(?:between|from)\s*'+AMOUNT+r'\s*(?:to|and|[-–])\s*'+AMOUNT,t)
 if not m:m=re.search(AMOUNT+r'\s*(?:to|[-–])\s*'+AMOUNT+r'\s*(?:rupees|inr|budget)?',t) if ('₹' in t or 'budget' in t or awaiting) else None
 if m:return budget_number(m[1]),budget_number(m[2])
 # avoid treating e.g. RAM 16GB or an iPhone 13 as prices
 m=re.search(r'(?:under|below|less than|up to|upto|max(?:imum)?(?: budget)?|budget(?: is| of)?|around|within)\s*'+AMOUNT,t)
 if m:return (None,budget_number(m[1]))
 m=re.search(r'(?:above|at least|minimum|min)\s*'+AMOUNT+r'(?!\s*(?:gb|mah|hz|inch))',t)
 if m:return (budget_number(m[1]),previous)
 m=re.search(r'₹\s*(\d[\d,]*(?:\.\d+)?\s*(?:k\b|lakh\b)?)',t)
 if m:return None,budget_number(m[1])
 if awaiting:
  n=budget_number(t)
  if n is not None:return None,n
 return None

def target(text):
 t=norm(text)
 # Exact model family name must stay intact, including numeric variants.
 m=re.search(r'\b(?:iphone|pixel)\s*\d{1,2}(?:\s*(?:pro max|pro|plus|mini|xl|e))?\b',t)
 if m:return 'Smartphones','Smartphones',m[0]
 m=re.search(r'\b(?:galaxy|redmi note|oneplus nord|oneplus|moto g|realme|iqoo neo)\s*[a-z]?\d+[a-z]?(?:\s+(?:ultra|pro plus|pro max|pro|plus|lite|fe|5g|4g)){0,2}\b',t)
 if m:return 'Smartphones','Smartphones',m[0]
 # Explicit categories and type names; never treat an accessory as a device.
 for cat,typ,pattern in RULES:
  if re.search(pattern,t,re.I):
   if typ=='Shoes':return 'Footwear',None,None
   if cat=='Watches' and typ=='Smartwatches':return 'Smartwatches','Smartwatches',None
   if cat=='Groceries':return cat,None,typ.lower().rstrip('s')
   if cat=='Beauty & Personal Care' and typ not in ('Beauty & Personal Care',):return cat,None,typ.lower() if typ in ('Shampoo','Soap') else None
   return cat,typ if typ not in ('Headphones','Watches') else None,None
 for phrase,cat in sorted(CATEGORY_ALIASES.items(),key=lambda p:-len(p[0])):
  if re.search(boundary(phrase),t):return cat,None,None
 # Newly imported category/subcategory names become targets with no code changes.
 for c in master.catalog_categories():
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
 return {'min':low,'max':high,'selected_min':f.get('min_price',min(low,f.get('max_price',low))),'selected_max':f.get('max_price',max(high,f.get('min_price',high))),'currency':cur,'count':master.count_matches(f),'criteria':scope},fac

def refinement(f,facet):
 # Prefer practical, high-signal controls. Return only documented values.
 priorities=['colour','size','gender','material','pattern','ram_gb','storage_gb','screen_inches','resolution','display_type','battery_mah','network','connection_type','processor','pack_size','capacity_l','watch_type','size_system','skin_type','net_weight_g','quantity_ml']
 available=sorted(facet['attributes'],key=lambda a:(priorities.index(a['id']) if a['id'] in priorities else 100,-a['coverage']))
 return {'brands':facet['brands'],'attributes':available[:18],'product_types':facet['product_types'],'criteria':f}

def update_attributes(text,f,fac):
 t=norm(text);attrs=dict(f.get('attributes') or {})
 # Actual facet brand names only. Unknown explicit brand becomes an empty match, not ignored.
 for b in sorted(fac['brands'],key=lambda x:-len(x['value'])):
  name=b['value']
  if len(name)>1 and re.search(boundary(norm(name)),t) and norm(name) not in {'and','or','a','the','in','to','on','for','as','it','by','new','only','best','show','under','up','from','with','all','one','my','go','yes','no','not','more','max','min'}:
   # Avoid matching unrelated very common brand names inside generic requests.
   if re.search(r'^(?:(?:i need|i want|need|want|find|show me|buy|looking for|recommend|a|an|some)\s+)*'+boundary(norm(name)),t) or re.search(r'\b(?:only|brand|by|from)\s+'+boundary(norm(name)),t):
    f['brand']=name;break
 # A known brand remains mandatory even if the selected type has zero records.
 for name in sorted(master.TITLE_BRANDS,key=len,reverse=True):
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
 if colour and f.get('category') in ('Clothing','Footwear','Fashion Accessories','Watches','Smartphones','Smartwatches','Headphones','Furniture','Appliances','Tablets'):
  attrs['colour']=colour[1]
 m=re.search(r'\bsize\s*[: -]?\s*(XXXL|XXL|XL|XS|S|M|L|\d+(?:\.\d+)?)\b',text,re.I)
 if m and f.get('category') in ('Clothing','Footwear','Fashion Accessories'):attrs['size']=m[1]
 for pat,k in [(r'\b(\d+)\s*gb\s*ram\b','ram_gb'),(r'\bram\s*(\d+)\s*gb\b','ram_gb'),(r'\b(\d+)\s*gb\s*(?:ssd|storage|rom)\b','storage_gb'),(r'\b(\d+)\s*mah\b','battery_mah'),(r'\b(\d+(?:\.\d+)?)\s*(?:inch|inches)\b','screen_inches')]:
  m=re.search(pat,t)
  if m and f.get('category') in ('Laptops','Smartphones','Televisions','Tablets','Headphones','Smartwatches'):
   attrs[k]={'min':float(m[1])} if 'at least' in t or 'minimum' in t else m[1]
 for a in fac['attributes']:
  if a['id']=='occasion' and f.get('product_type'):continue
  if a['id']=='watch_type' and f.get('category')=='Smartwatches':continue
  if a['id'] not in ('material','pattern','gender','connection_type','resolution','display_type','network','skin_type','storage_type','watch_type','occasion'):continue
  for v in sorted(a['values'],key=lambda v:-len(v['value'])):
   value=v['value']
   if len(value)>1 and re.search(boundary(norm(value)),t):attrs[a['id']]=value;break
 # Never silently ignore explicit television resolution requirements.
 if f.get('category')=='Televisions':
  m=re.search(r'\b(4k|8k|full hd|qhd|hd ready)\b',t)
  if m:attrs['resolution']=m[1]
 f['attributes']=attrs
 return f

def shopping_chat(message,preferences=None,*,session_id=None,owner=None,language='auto',history=(),recent_ids=(),reserve_ai=None,reserve_web=None,action=None):
 p=copy.deepcopy(master.session_get(session_id,owner) or preferences or {})
 if not isinstance(p,dict):p={}
 if session_id and master.session_get(session_id,owner) is None:session_id=None
 t=norm(message)
 if action and action.get('type') not in ('budget','refine','reset_filters'):raise ValueError('Unsupported action')
 def finish(result):
  result['session_id']=master.session_save(session_id,owner,result['preferences'],[x['id'] for x in result.get('products',[])], [x['id'] for x in result['comparison']['products']] if result.get('comparison') else [])
  return result
 f=copy.deepcopy(_base(p))
 if t in ('start over','reset','new search','clear preferences'):
  return finish(_respond('What product are you looking for?',{}))
 if not action and (language in ('hi','te') or re.search(r'[\u0900-\u097f\u0c00-\u0c7f]',message) or re.search(r'\b(?:research online|web search|live price|latest price|current price|what is ram|how are you)\b',t)):
  # Keep existing explicitly separate web-research/general multilingual functionality.
  d=legacy_chat(message,p,language=language,history=history,recent_ids=recent_ids,reserve_ai=reserve_ai,reserve_web=reserve_web);return d
 if not action and t in ('hello','hi','hey','good morning','thanks','thank you'):
  return finish(_respond('What product are you looking for?' if t not in ('thanks','thank you') else 'You’re welcome. You can refine your shortlist or look for another product.',p))
 prev_ids=p.get('last_ids') or list(recent_ids)
 if not action and prev_ids and (t.startswith('compare') or re.search(r'\b(?:which|better|highest|lowest)\b',t)):
  if t.startswith('compare'):
   nums=[int(x) for x in re.findall(r'\b([1-5])\b',t)]
   ids=[prev_ids[i-1] for i in nums if i<=len(prev_ids)] if nums else prev_ids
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
   return finish(_respond(f"{chosen[1]['name']} has the {'lowest' if metric=='price' else 'highest'} documented {metric.replace('_',' ')} among the products with that value recorded. Missing values were not compared.",p,[chosen[1]]))
 cat,typ,query=target(message) if not action else (None,None,None)
 more=bool(re.search(r'\b(?:show (?:five )?more|more options|five more|next five|more products)\b',t))
 switch=bool(cat and (not f.get('category') or norm(cat)!=norm(f['category']) or (typ and norm(typ)!=norm(f.get('product_type','')) and not t.startswith(('show only','only')) ) or (query and query!=f.get('q'))))
 if switch:
  f={'category':cat,'currency':'INR'}
  if typ:f['product_type']=typ
  if query:f['q']=query
  p={'criteria':f}
 if not f.get('category'):
  if not cat:
   # Named arbitrary catalog query is tried by exact title tokens, not a fictional result.
   raw=re.sub(r'^(?:i (?:want|need)|find|show me|buy|looking for)\s+','',t)
   raw=re.split(r'\b(?:under|below|between|budget|within|up to)\b',raw,maxsplit=1)[0].strip()
   if raw and len(tokens(raw)) and len(raw)<80:
    hits=master.all_matches({'q':raw,'currency':'INR'})
    if hits and len({a['category'] for a in hits})==1:
     f={'category':hits[0]['category'],'q':raw,'currency':'INR'}
   if not f.get('category'):
    return finish(_respond('What product are you looking for? I can search the imported catalog by category, brand or product name.',p))
  else:f={'category':cat,'currency':'INR',**({'product_type':typ} if typ else {})}
 if action:
  typ_action=action['type']
  if typ_action=='budget':
   f['min_price']=action.get('min_price');f['max_price']=action.get('max_price');p['budget_confirmed']=True
  elif typ_action=='refine':
   if 'brand' in action:f['brand']=action.get('brand') or None
   if 'product_type' in action:f['product_type']=action.get('product_type') or None
   if 'attributes' in action:f['attributes']=action['attributes']
  else:
   for k in ('brand','attributes','product_type'):f.pop(k,None)
 else:
  # Resolve brand and feature choices against actual category records before applying filters.
  scope={k:v for k,v in f.items() if k not in ('brand','attributes','min_price','max_price')}
  fac=master.facets(scope)
  f=update_attributes(message,f,fac)
  parsed=extract_budget(message,f.get('max_price'),not p.get('budget_confirmed'))
  if parsed is not None:
   mn,mx=parsed
   if mn is not None:f['min_price']=mn
   if mx is not None:f['max_price']=mx
   p['budget_confirmed']=True
  if re.search(r'\b(?:no budget|any price|no limit|any budget)\b',t):
   f.pop('min_price',None);f.pop('max_price',None);p['budget_confirmed']=True
  if re.search(r'\b(?:cheaper|cheapest|lower price)\b',t) and prev_ids:
   previous=master.all_matches({},prev_ids)
   if previous:f['max_price']=min(f.get('max_price',1e7),max(0,min(a['price'] for a in previous)-.01));p['budget_confirmed']=True
  for use in ('gaming','coding','college','office','photography','running','travel'):
   if re.search(boundary(use),t):p['use_case']=use
 if f.get('min_price') is not None and f.get('min_price')<0 or f.get('max_price') is not None and f['max_price']<0 or f.get('min_price') is not None and f.get('max_price') is not None and f['min_price']>f['max_price']:
  # keep last valid preferences on malformed budget.
  raise ValueError('Minimum budget must not exceed maximum; prices must be non-negative.')
 p=_prefs(f,p)
 widget,fac=slider(f)
 if not widget:
  return finish(_respond('No documented products match those requirements. You can change the brand, product type, or filters. I will not invent alternatives.',p,refinements=refinement(f,master.facets({'category':f['category'],'currency':f.get('currency','INR')}))))
 if not p.get('budget_confirmed'):
  return finish(_respond(f"What is your preferred budget for {f.get('product_type') or f['category']}? The slider uses the recorded catalog price range.",p,slider=widget))
 # Repeated query may modify filters; reset exclusions except "more".
 excludes=p.get('shown_ids',[]) if more else []
 priorities=[x for x in [p.get('use_case'), 'cheap' if 'cheaper' in t or 'cheapest' in t else None,'rating' if 'rating' in t else None] if x]
 top,count=master.recommend(f,priorities,excludes)
 p['shown_ids']=(list(dict.fromkeys(excludes+[x['id'] for x in top])))[-500:]
 p['last_ids']=[x['id'] for x in top]
 if not top:return finish(_respond('No more documented matches.' if more else 'No products match this budget and these filters. Adjust the range or remove a filter.',p,slider=widget,refinements=refinement(f,fac)))
 comp=master.comparison(p['last_ids']) if len(top)>1 else None
 cheapest=min(top,key=lambda x:x['price']);rated=[x for x in top if x['rating'] is not None]
 conclusion=f"Best overall in this shortlist: {top[0]['name']}. Lowest recorded price: {cheapest['name']} ({cheapest['currency']} {cheapest['price']:,.2f})."
 if rated:
  best=max(rated,key=lambda x:x['rating']);conclusion+=f" Highest recorded rating: {best['name']} ({best['rating']}/5)."
  if best['review_count'] is None:conclusion+=' Review count is unavailable; rating reliability is limited.'
 else:conclusion+=' Ratings are not recorded, so a highest-rated recommendation cannot be established.'
 if not any(a['review_count'] is not None and a['review_count']>0 for a in top):conclusion+=' Without review counts, a reliable value-for-money winner cannot be established.'
 if len(top)>1 and cheapest['id']!=top[0]['id']:conclusion+=' The lower-priced option is cheaper; the top score uses documented match, rating evidence, price and feature coverage.'
 conclusion+=' Compare the documented features and prices below. Historical prices and actual availability must be checked with the seller.'
 refined_scope={k:v for k,v in f.items() if k not in ('brand','attributes')}
 return finish(_respond(f"Found {count:,} matching catalog products. Here are {len(top)} ranked matches.",p,top,comp,widget,refinement(f,master.facets(refined_scope)),matching_count=count,conclusion=conclusion))
