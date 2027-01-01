"""Evidence-bound shopping tools. No model output is treated as a product record."""
import re, base64, binascii, struct, uuid
from pathlib import Path
from backend import master
from backend.taxonomy import norm
from backend.product_title import display_name as _display_name
from backend import plain_language as plain
from typing import Literal

MODES=('auto','quick','guided','compare','advisor')
SORTS=('recommended','price_asc','price_desc','rating','reviews','value','feature_match','discount')
# Explicit lexical aliases, not a claim of unrestricted translation.
ALIASES={
 'स्मार्टफोन':'smartphone','मोबाइल':'phone','फोन':'phone','लैपटॉप':'laptop','टीवी':'tv','जूते':'shoes','जूतें':'shoes','कुर्ती':'kurti','कुर्तियां':'kurti','साड़ी':'saree','कपड़े':'clothing','घड़ी':'watch','हेडफोन':'headphones','ईयरफोन':'earphones','काले':'black','काला':'black','सफेद':'white','नीले':'blue','लाल':'red','सैमसंग':'Samsung','नाइकी':'Nike','सोनी':'Sony','कपास':'cotton','कॉटन':'cotton','साइज़':'size','साइज':'size','मीडियम':'size M','बजट':'budget','के अंदर':'under','से कम':'under','तक':'under','रुपये':'','रुपए':'','दिखाओ':'show','चाहिए':'need','तुलना':'compare','सस्ता':'cheaper','उपहार':'gift','जन्मदिन':'birthday','माँ':'mother','पिता':'father',
 'స్మార్ట్‌ఫోన్':'smartphone','స్మార్ట్ ఫోన్':'smartphone','మొబైల్':'phone','ఫోన్':'phone','ల్యాప్‌టాప్':'laptop','ల్యాప్ టాప్':'laptop','ల్యాప్‌టాప్స్':'laptops','టీవీ':'tv','షూస్':'shoes','బూట్లు':'shoes','కుర్తీ':'kurti','చీర':'saree','బట్టలు':'clothing','వాచ్':'watch','హెడ్‌ఫోన్స్':'headphones','ఇయర్‌ఫోన్స్':'earphones','నలుపు':'black','తెలుపు':'white','నీలం':'blue','ఎరుపు':'red','శామ్‌సంగ్':'Samsung','నైక్':'Nike','సోనీ':'Sony','పత్తి':'cotton','సైజు':'size','పరిమాణం':'size','బడ్జెట్':'budget','లోపు':'under','కంటే తక్కువ':'under','రూపాయలు':'','చూపించు':'show','కావాలి':'need','పోల్చు':'compare','చౌక':'cheaper','బహుమతి':'gift','పుట్టినరోజు':'birthday','అమ్మ':'mother','నాన్న':'father',
 'रनिंग':'running','स्पोर्ट्स':'sports','शूज़':'shoes','शूज':'shoes','कुर्तीस':'kurtis','स्मार्ट वॉच':'smartwatch','रनिंग शूज':'running shoes','और':'and','మరియు':'and','క్రీడా':'sports','రన్నింగ్':'running','స్మార్ట్‌వాచ్':'smartwatch','jute':'shoes','joote':'shoes','kapde':'clothing','kaala':'black','kala':'black','safed':'white','neela':'blue','laal':'red','chahiye':'need','chahie':'need','dikhao':'show','dikhana':'show','ke andar':'under','se kam':'under','tak':'under','rupaye':'','sasta':'cheaper','tohfa':'gift','maa':'mother','papa':'father','janamdin':'birthday'}
ALIASES.update({'जूता':'shoes','चप्पल':'slippers','सैंडल':'sandals','महिला':'women','पुरुष':'men','मेरे लिए':'for me','मेरी माँ':'mother','पिताजी':'father','बहन':'sister','भाई':'brother','दोस्त':'friend','बच्चे':'child','साल':'years','शादी':'wedding','हजार':'k','हज़ार':'k','किलो':'kg','दाम':'price','बिना':'without','ग्रे':'grey','गुलाबी':'pink','చెప్పులు':'slippers','సాండల్స్':'sandals','మహిళలు':'women','పురుషులు':'men','అక్క':'sister','చెల్లి':'sister','అన్న':'brother','తమ్ముడు':'brother','స్నేహితుడు':'friend','పిల్లలు':'child','పెళ్లి':'wedding','సంవత్సరాలు':'years','వేలు':'k','గులాబీ':'pink','ధర':'price','वाली':'','वाला':'','बढ़ाओ':'increase','कम करो':'decrease','के लिए':'for','పెంచు':'increase','తగ్గించు':'decrease','కోసం':'for','mujhe':'need','mere liye':'for me','dost':'friend','behen':'sister','bhai':'brother','shaadi':'wedding','hazaar':'k','hazaaron':'k','sandal':'sandals','mehenga':'expensive'})
ALIASES.update({'ke liye':'for','wala':'','wali':'','batao':'show','achha':'good','acha':'good','kuch':'something','bhi':'','kaunsa':'which','kaunsi':'which','konsa':'which'})
ALIASES.update({'naku':'need','naaku':'need','kavali':'need','kaavali':'need','lopu':'under','chupinchu':'show','chupinchandi':'show','nalupu':'black','telupu':'white','vaddu':'not','nahi chahiye':'not','nahi':'not'})
ALIASES.update({'बैटरी बैकअप':'battery backup','गेमिंग':'gaming','प्रोग्रामिंग':'programming','कोडिंग':'coding','सिर्फ':'only','केवल':'only','नहीं चाहिए':'not','हटा दो':'forget','तुलना करो':'compare','पहले दो':'first two','బ్యాటరీ బ్యాకప్':'battery backup','గేమింగ్':'gaming','కోడింగ్':'coding','ప్రోగ్రామింగ్':'programming','మాత్రమే':'only','వద్దు':'not','మొదటి రెండు':'first two','polchandi':'compare','polchu':'compare','sirf':'only','matrame':'only','maatrame':'only','pehle do':'first two','budget badhao':'increase budget','budget penchu':'increase budget'})
def detect(text,language='auto'):
 if language!='auto':return language
 if re.search('[\u0900-\u097f]',text):return 'hi'
 if re.search('[\u0c00-\u0c7f]',text):return 'te'
 if re.search(r'\b(naku|naaku|kavali|kaavali|lopu|chupinchu|chupinchandi|nalupu|telupu|vaddu|matrame|maatrame|polchandi|polchu|penchu|ante enti|ante emiti|ante yenti|enti|emiti|ela unnavu|ela unnaru|ela unnava|ela|enduku)\b',text,re.I):return 'te'
 if re.search(r'\b(chahiye|dikhao|joote|jute|sasta|ke andar|se kam|rupaye|tak|mujhe|hazaar|behen|bhai|sirf|pehle do|badhao|kya hai|kya hota hai|matlab|kaise ho|kaise|kyun|kyon|ke liye|wala|wali|batao|achha|kaunsa|kaunsi)\b',text,re.I):return 'hinglish'
 return 'en'
def normalize(text):
 import unicodedata
 text=re.sub(r'(?i)\b([a-z][a-z0-9-]*)\s+(?:nahi chahiye|nahi|vaddu)\b',r'not \1',text)
 s=''.join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text)
 for src,dest in sorted(ALIASES.items(),key=lambda x:-len(x[0])):
  s=re.sub(r'(?<!\w)'+re.escape(src)+r'(?!\w)',dest,s,flags=re.I)
 # Indian-language budget usually places "under" after amount; normalize word order.
 s=re.sub(r'((?:₹\s*)?\d[\d,]*(?:\.\d+)?\s*(?:k\b|lakh\b)?)\s+under\b',r'under \1',s,flags=re.I)
 s=re.sub(r'\bmedium\s+size\b|\bsize\s+medium\b', 'size M',s,flags=re.I)
 return re.sub(r'\s+',' ',s).strip()

LOCAL={
 'hi':{'clarify':'आप क्या खरीदना चाहते हैं?','ask':'आप क्या खरीदना चाहते हैं?','budget':'आपका बजट कितना है?','found':'मुझे ये उत्पाद मिले। नीचे देखें।\n\nकीमत की जानकारी: '+'ये पुरानी दर्ज (historical) कीमतें हैं, आज की कीमत नहीं। खरीदने से पहले कीमत और स्टॉक जांच लें।','empty':'इन विकल्पों के लिए कोई उत्पाद नहीं मिला। बजट या फ़िल्टर बदलकर देखें।','compare':'यह रही साथ-साथ तुलना। मेरा सुझाव तालिका के नीचे है।','gift':'उपहार किसके लिए है?','bundle':'आपके कुल बजट में ये सेट मिले। नीचे देखें।'},
 'te':{'clarify':'మీరు ఏమి కొనాలనుకుంటున్నారు?','ask':'మీరు ఏమి కొనాలనుకుంటున్నారు?','budget':'మీ బడ్జెట్ ఎంత?','found':'నాకు ఈ ఉత్పత్తులు దొరికాయి. కింద చూడండి.\n\nధర గమనిక: '+'ఇవి పాత నమోదైన (historical) ధరలు, నేటి ధరలు కాదు. కొనే ముందు ధర, స్టాక్ చూసుకోండి.','empty':'ఈ ఎంపికలకు ఉత్పత్తులు లేవు. బడ్జెట్ లేదా ఫిల్టర్ మార్చి చూడండి.','compare':'ఇది పక్కపక్క పోలిక. నా సూచన పట్టిక కింద ఉంది.','gift':'బహుమతి ఎవరి కోసం?','bundle':'మీ మొత్తం బడ్జెట్‌లో ఈ సెట్లు దొరికాయి. కింద చూడండి.'},
 'hinglish':{'clarify':'Aap kya kharidna chahte hain?','ask':'Aap kya kharidna chahte hain?','budget':'Aapka budget kitna hai?','found':'Mujhe ye products mile. Neeche dekhein.\n\nPrice note: '+'Ye purani saved (historical) prices hain, aaj ki price nahi. Buy karne se pehle price aur stock check kar lein.','empty':'In choices ke liye koi product nahi mila. Budget ya filter badal kar dekhein.','compare':'Ye rahi side-by-side comparison. Mera suggestion table ke neeche hai.','gift':'Gift kiske liye hai?','bundle':'Aapke total budget mein ye sets mile. Neeche dekhein.'}}
def localize(result,lang):
 if lang=='en':result.pop('_v3_phrase',None);return result
 text=result['text']; key=result.pop('_v3_phrase',None)
 if not key:
  key='found' if result.get('products') else 'compare' if result.get('comparison') else 'budget' if result.get('budget_slider') and text.startswith('What is') else 'empty' if text.startswith('No ') else 'ask' if text.startswith('What product') else None
 if not key:
  if text.startswith('Choose at least two'):key='choose_two'
  elif text.startswith('That specification is not recorded'):key='no_spec'
  elif text.startswith('What is your total budget'):key='total_budget'
  elif text.startswith('You’re welcome'):key='thanks'
  elif text.startswith('No documented products'):key='empty'
 for language,phrases in {
  'hi':{'choose_two':'तुलना के लिए दो उत्पाद चुनें। कौन-से दो नंबर?','no_spec':'यह जानकारी इन उत्पादों के लिए नहीं है। इसलिए सही तुलना नहीं हो सकती।','total_budget':'सभी उत्पादों के लिए कुल बजट कितना है?','thanks':'धन्यवाद! फ़िल्टर बदलें या और उत्पाद देखें।'},
  'te':{'choose_two':'పోలిక కోసం రెండు ఉత్పత్తులు ఎంచుకోండి. ఏ రెండు నంబర్లు?','no_spec':'ఈ వివరం ఈ ఉత్పత్తులకు లేదు. అందుకే సరైన పోలిక చేయలేను.','total_budget':'అన్ని ఉత్పత్తులకు మొత్తం బడ్జెట్ ఎంత?','thanks':'ధన్యవాదాలు! ఫిల్టర్ మార్చండి లేదా మరిన్ని ఉత్పత్తులు చూడండి.'},
  'hinglish':{'choose_two':'Compare ke liye do products chunein. Kaun se do number?','no_spec':'Ye detail in products ke liye nahi hai. Isliye sahi comparison nahi ho sakta.','total_budget':'Sab products ka total budget kitna hai?','thanks':'Shukriya! Filter badlein ya aur products dekhein.'}
 }.items():LOCAL[language].update(phrases)
 if key in LOCAL.get(lang,{}):
  result['text']=LOCAL[lang][key]
  if key=='gift' and result.get('gift_missing'):
   translations={'hi':{'recipient':'प्राप्तकर्ता','occasion':'अवसर','product interest or category':'रुचि या श्रेणी','budget':'बजट'},'te':{'recipient':'ఎవరి కోసం','occasion':'సందర్భం','product interest or category':'ఆసక్తి లేదా వర్గం','budget':'బడ్జెట్'},'hinglish':{'recipient':'kiske liye','occasion':'occasion','product interest or category':'interest ya category','budget':'budget'}}
   prefix={'hi':'बस यह बताएं — ','te':'ఇది చెప్పండి — ','hinglish':'Bas ye batayein — '}
   result['text']=prefix[lang]+', '.join(translations[lang][x] for x in result['gift_missing'])+'.'
 result['language']=lang
 return result

def mode_for(t,mode='auto',remembered=None):
 if mode!='auto':return mode
 if re.search(r'\bcompare\b|\bversus\b',t):return 'compare'
 if re.search(r'\b(?:trade.off|advisor|advice|which should|worth spending|gift|for gaming|for coding)\b',t):return 'advisor'
 if re.search(r'\b(?:under|below|within|budget)\b|₹',t):return 'quick'
 return remembered if remembered in MODES[1:] and remembered!='compare' else 'guided'

def sort_products(ps,sort):
 keys={'price_asc':lambda p:p['price'],'price_desc':lambda p:-p['price'],
 'rating':lambda p:-(p['adjusted_rating'] if p.get('adjusted_rating') is not None else -1),
 'reviews':lambda p:-(p['review_count'] if p['review_count'] is not None else -1),
 'value':lambda p:-p['score_breakdown']['value'],'feature_match':lambda p:-p['score_breakdown']['features'],
 'discount':lambda p:-(p['discount'] if p.get('discount') is not None else -1)}
 return sorted(ps,key=lambda p:(keys[sort](p),-p.get('score',0),p['id'])) if sort in keys else ps

def pros_cons(p):
 positive=[{'fact':line,'source':'Saved detail'} for line in plain.readable_specs(p.get('specs'),4)]
 if p['rating'] is not None:positive.append({'fact':f"Saved rating {p['rating']}/5",'source':'Old saved rating'})
 limitations=[{'fact':"Today's price and stock are not confirmed",'source':'Old saved price'}]
 for k,label in [('review_count','Review count'),('images','Product photos'),('warranty','Warranty')]:
  if not p.get(k):limitations.append({'fact':label+' is missing','source':'Not in my saved list'})
 return {'advantages':positive[:4],'limitations':limitations[:4],'note':'These are saved details. Real performance is not tested here.'}

def related(pid,filters,kind='similar'):
 p=master.get_product(pid)
 if not p:raise KeyError(pid)
 if filters.get('currency') and filters['currency']!=p['currency']:return []
 if filters.get('category') and master.ident(filters['category'])!=master.ident(p['category']):return []
 f={'category':p['category'],'currency':p['currency'],**{k:v for k,v in filters.items() if k in ('min_price','max_price','min_rating','brand','brands','exclude_brands','attributes','exclude_attributes','subcategory','q') and v is not None}}
 if filters.get('product_type') and norm(filters['product_type'])!=norm(p['product_type']):return []
 if p['product_type']:f['product_type']=p['product_type']
 if 'max_price' not in f:f['max_price']=p['price']
 if kind=='cheaper':f['max_price']=min(f.get('max_price',1e7),p['price']-.01)
 if f.get('min_price',0)>f.get('max_price',1e7):return []
 ps=master.all_matches(f); attrs=p['attributes']
 ranked=master.scoring(ps,f)
 def key(a):
  shared=sum(1 for k,v in attrs.items() if k in a['attributes'] and norm(v['value'])==norm(a['attributes'][k]['value']))
  if kind=='higher_rated':return (-(a.get('adjusted_rating') or 0),-a['score'],a['price'])
  if kind=='cheaper':return (a['price'],-shared,-a['score'])
  return (-shared,abs(a['price']-p['price']),-a['score'])
 if kind=='higher_rated':ranked=[a for a in ranked if a['rating'] is not None and (p['rating'] is None or a['rating']>p['rating'])]
 return list(master.dedup([a for a in sorted(ranked,key=key) if a['fingerprint']!=p['fingerprint']]))[:5]

def tradeoffs(ps):
 if len(ps)<2 or len({p['currency'] for p in ps})!=1:return []
 base=min(ps,key=lambda p:p['price']); rows=[]
 for p in sorted(ps,key=lambda p:p['price']):
  if p['id']==base['id']:continue
  common=set(base['specs'])&set(p['specs'])
  diffs=[{'attribute':plain.spec_label(k),'cheaper':plain.spec_value(k,base['specs'][k]),'other':plain.spec_value(k,p['specs'][k])} for k in sorted(common) if base['specs'][k]!=p['specs'][k]][:6]
  rows.append({'cheaper':_display_name(base),'other':_display_name(p),'currency':p['currency'],'price_difference':round(p['price']-base['price'],2),'differences':diffs,'note':'Paying more does not always mean better. Check the details above.'})
 return rows

def bundles(categories,budget,currency='INR',required=None):
 """Bounded beam search, cheapest candidates retained to ensure feasible combinations."""
 if not 2<=len(categories)<=5 or len(set(categories))!=len(categories):raise ValueError('Choose 2–5 distinct categories')
 known={x['name'] for x in master.catalog_categories()}
 if any(c not in known for c in categories):raise ValueError('Choose actual catalog categories')
 # Reserve the minimum documented cost for all categories first, then sample
 # several price bands within the remaining budget; no mandatory purchase is assumed.
 minima={}
 for cat in categories:
  if required and cat in required:
   item=required[cat]
   if item['currency']!=currency:return []
   minima[cat]=item['price']
  else:
   rows,_=master.paginated({'category':cat,'currency':currency,'max_price':budget,'sort':'price_asc'},1,1)
   if not rows:return []
   minima[cat]=rows[0]['price']
 slack=budget-sum(minima.values())
 if slack<0:return []
 beam=[([],0,0)]
 for c in categories:
  f={'category':c,'currency':currency,'max_price':min(budget,minima[c]+slack)}
  if required and c in required:candidates=[required[c]]
  else:
   cheap,_=master.paginated({**f,'sort':'price_asc'},1,16);sample=list(cheap)
   for fraction in (.25,.5,.75):
    low=minima[c]+slack*fraction/len(categories)
    rows,_=master.paginated({**f,'min_price':low},1,8);sample.extend(rows)
   candidates=master.scoring(list(master.dedup(sample)),f) if sample else []
  next_=[]
  for ps,total,score in beam:
   for p in candidates:
    cost=round(total+p['price'],2)
    if cost<=budget and p['id'] not in {a['id'] for a in ps}:next_.append((ps+[p],cost,score+p.get('score',0)))
  # Keep the cheapest partial combinations as well as highest scoring.
  beam=sorted(next_,key=lambda x:(-x[2],x[1]))[:40]+sorted(next_,key=lambda x:x[1])[:10]
  if not beam:break
 out=[];seen=set()
 for ps,total,score in sorted(beam,key=lambda x:(-x[2],x[1])):
  ids=tuple(p['id'] for p in ps)
  if ids in seen:continue
  seen.add(ids);out.append({'products':ps,'total':total,'currency':currency,'remaining':round(budget-total,2),'compatibility':'Not sure these work together. Please check before you buy.'})
  if len(out)==3:break
 return out

_schema_ready_cache={}
def schema_ready():
 # Positive result cached per DB (health/chat call this per request;
 # schema version only appears via owner migration + restart/clear).
 # False is never cached, mirroring master.ready().
 key=master._db_key()
 if _schema_ready_cache.get(key):return True
 try:
  with master.transaction(readonly=True) as c:ok=bool(master.q(c,'SELECT version FROM v3_schema_version WHERE version=?',('1',)).fetchone())
 except Exception:return False
 if ok:_schema_ready_cache[key]=True
 return ok
def ensure_schema():
 with master.transaction() as c:
  for sql in Path(__file__).with_name('v3_schema.sql').read_text().split(';'):
   if sql.strip():c.execute(sql)
  master.q(c,"INSERT INTO v3_schema_version(version) VALUES (?) ON CONFLICT DO NOTHING",('1',))
  master.q(c,"INSERT INTO v3_schema_version(version) VALUES (?) ON CONFLICT DO NOTHING",('2',))
def reviews(pid):
 from backend import evidence
 return evidence.reviews(pid)
def compatibility(a,b):
 from backend import evidence
 if a==b or len(master.all_matches({},[a,b]))!=2:raise KeyError('Two distinct existing products required')
 return evidence.compatibility(a,b)
def size_assistance(pid,measurements=None):
 from backend import evidence
 return evidence.size_assistance(pid,measurements)
def validate_image(encoded,mime,criteria=None):
 from backend import evidence
 return evidence.search_image(encoded,mime,criteria)
