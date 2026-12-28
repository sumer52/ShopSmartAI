"""Evidence-preserving taxonomy and attribute extraction. No inferred inventory."""
import re, unicodedata
from backend.retrieval import is_catalog_item

# Every rule is an explicit title/record match. More specific types come first.
FASHION=[
 ('Footwear','Running Shoes',r'\brunning shoes?\b'),('Footwear','Sports Shoes',r'\b(?:sports?|training|walking|gym|football|basketball) shoes?\b'),
 ('Footwear','Sneakers',r'\bsneakers?\b'),('Footwear','Formal Shoes',r'\bformal shoes?\b'),('Footwear','Sandals',r'\bsandals?\b'),('Footwear','Slippers',r'\b(?:slippers?|flip[ -]flops?)\b'),('Footwear','Boots',r'\bboots?\b'),('Footwear','Shoes',r'\b(?:shoes?|loafers?|heels?|flats?|footwear)\b'),
 ('Watches','Smartwatches',r'\b(?:smart ?watches?|fitness bands?)\b'),('Watches','Watches',r'\b(?:watches|watch)\b'),
 ('Clothing','Kurtis',r'\bkurtis?\b'),('Clothing','Kurtas',r'\bkurtas?\b'),('Clothing','Sarees',r'\bsarees?\b'),('Clothing','T-Shirts',r'\bt[ -]?shirts?\b'),('Clothing','Shirts',r'\bshirts?\b'),
 ('Clothing','Jeans',r'\bjeans?\b'),('Clothing','Dresses',r'\bdress(?:es)?\b'),('Clothing','Trousers',r'\b(?:trousers?|chinos?|pants?)\b'),('Clothing','Jackets',r'\b(?:jackets?|coats?|blazers?)\b'),
 ('Clothing','Skirts',r'\bskirts?\b'),('Clothing','Shorts',r'\bshorts\b'),('Clothing','Sweaters',r'\b(?:sweaters?|sweatshirts?|hoodies?)\b'),('Clothing','Tops',r'\btops?\b'),('Clothing','Leggings',r'\b(?:leggings?|tights?)\b'),('Clothing','Sleepwear',r'\b(?:nightwear|pyjamas?|pajamas?|sleepwear)\b'),
 ('Fashion Accessories','Bags',r'\b(?:bags?|backpacks?|handbags?|trolley|luggage|clutches?)\b'),('Fashion Accessories','Jewellery',r'\b(?:jewellery|jewelry|earrings?|necklaces?|bracelets?|bangles?|rings?)\b'),
 ('Fashion Accessories','Sunglasses',r'\b(?:sunglasses|spectacles|eyewear)\b'),('Fashion Accessories','Belts',r'\bbelts?\b'),('Fashion Accessories','Wallets',r'\bwallets?\b'),('Fashion Accessories','Scarves',r'\b(?:scarves|scarfs|stoles?|dupattas?)\b'),('Fashion Accessories','Caps',r'\b(?:caps?|hats?)\b'),('Fashion Accessories','Socks',r'\bsocks?\b')]
ELECTRONICS=[
 ('Computer Accessories','Device Accessories',r'\b(?:case for|cover for|screen protector|tempered glass|replacement battery|laptop bag|laptop stand|laptop sleeve|keyboard cover|watch strap|watch band|tv remote|remote control for|compatible with|carrying case|laptop table|lap desk)\b'),
 ('Televisions','Televisions',r'\b(?:televisions?|(?:smart|led|oled|qled|4k|android) tvs?|tvs?)\b'),
 ('Headphones','Earbuds',r'\b(?:ear ?buds?|tws|airpods)\b'),('Headphones','Earphones',r'\b(?:earphones?|neckbands?)\b'),('Headphones','Headphones',r'\b(?:headphones?|headsets?)\b'),
 ('Smartphones','Smartphones',r'\b(?:smartphones?|mobile phones?|iphone|android phone|phones?)\b'),('Laptops','Laptops',r'\b(?:laptops?|notebook computer|macbook|chromebook|thinkpad|ideapad|vivobook)\b'),
 ('Tablets','Tablets',r'\b(?:tablets?|ipad)\b'),('Cameras','Cameras',r'\b(?:cameras?|dslr)\b'),
 ('Computer Accessories','Keyboards',r'\bkeyboards?\b'),('Computer Accessories','Mice',r'\b(?:mouse|mice)\b'),('Computer Accessories','Monitors',r'\bmonitors?\b'),('Computer Accessories','Chargers',r'\b(?:chargers?|charging adapters?|power banks?)\b'),('Computer Accessories','Cables',r'\bcables?\b'),('Computer Accessories','Speakers',r'\bspeakers?\b'),('Computer Accessories','Storage Devices',r'\b(?:ssds?|hard drives?|flash drives?|memory cards?)\b'),
 ('Appliances','Refrigerators',r'\b(?:refrigerators?|fridges?)\b'),('Appliances','Washing Machines',r'\bwashing machines?\b'),('Appliances','Air Conditioners',r'\bair conditioners?\b'),('Appliances','Microwaves',r'\bmicrowaves?\b'),('Appliances','Air Fryers',r'\bair fryers?\b'),('Appliances','Vacuum Cleaners',r'\bvacuum cleaners?\b'),('Appliances','Mixers',r'\b(?:mixer grinders?|blenders?)\b'),('Appliances','Water Purifiers',r'\bwater purifiers?\b'),('Appliances','Fans',r'\b(?:ceiling|table|pedestal) fans?\b')]
HOME=[('Furniture','Sofas',r'\bsofas?\b'),('Furniture','Chairs',r'\bchairs?\b'),('Furniture','Tables',r'\b(?:tables?|desks?)\b'),('Furniture','Beds',r'\b(?:beds?|mattresses?)\b'),
 ('Beauty & Personal Care','Shampoo',r'\bshampoos?\b'),('Beauty & Personal Care','Skincare',r'\b(?:face wash|sunscreen|moisturizers?|serum|facial cream)\b'),('Beauty & Personal Care','Makeup',r'\b(?:lipsticks?|kajal|mascara|makeup)\b'),('Beauty & Personal Care','Fragrance',r'\b(?:perfumes?|deodorants?)\b'),('Beauty & Personal Care','Soap',r'\b(?:soaps?|body wash)\b'),
 ('Groceries','Rice',r'\brice\b'),('Groceries','Tea',r'\btea\b'),('Groceries','Coffee',r'\bcoffee\b'),('Groceries','Juice',r'\bjuices?\b'),('Groceries','Biscuits',r'\bbiscuits?\b'),('Groceries','Milk',r'\bmilk\b'),('Groceries','Cooking Oil',r'\b(?:cooking|sunflower|groundnut|olive) oil\b')]
PET=[('Pet Supplies','Dog Food',r'\bdog food\b'),('Pet Supplies','Cat Food',r'\bcat food\b'),('Pet Supplies','Dog Treats',r'\bdog treats?\b'),('Pet Supplies','Cat Treats',r'\bcat treats?\b'),('Pet Supplies','Pet Food',r'\bpet food\b')]
GROCERY={'Chips,Namkeen & Snacks','Coffee','Ghee & Oils','Juices','Rice & Rice Products','Sugar, Jaggery & Salt','Tea','Groceries','Masalas & Spices','Chocolates & Sweets','Dals & Pulses','Dry Fruits, Nuts & Seeds','Biscuits','Ready To Cook','Atta & Flours','Ketchups & Spreads','Noodles & Pasta','Soft Drinks','Dairy','Breakfast Cereals','Pickles & Chutney','Health Drink Mix','Cooking Sauces & Vinegar','Jams & Honey','Baking','Eggs','Baby Foods'}
PERSONAL={'Baby Bath & Skin Care','Creams, Lotions, Skin Care','Deos, Perfumes & Talc','Hair Care','Beauty & Personal Care','Soaps & Body Wash','Oral Care','Diapers & Wipes','Shaving Needs','Sanitary Needs','Kajal & Makeup','Wellness & Common Pharma'}
HOUSEHOLD={'Repellants & Fresheners','Floor & Other Cleaners','Detergents & Laundry','Pooja Needs','Utensil Cleaners','Paper & Disposables'}
DEPARTMENTS={'Pet Supplies':'Pets','Clothing':'Fashion','Footwear':'Fashion','Watches':'Fashion','Fashion Accessories':'Fashion','Smartwatches':'Electronics','Smartphones':'Electronics','Laptops':'Electronics','Televisions':'Electronics','Tablets':'Electronics','Cameras':'Electronics','Computer Accessories':'Electronics','Other Electronics':'Electronics','Headphones':'Electronics','Appliances':'Home & Living','Furniture':'Home & Living','Home & Kitchen':'Home & Living','Groceries':'Food & Grocery','Beauty & Personal Care':'Beauty & Wellness','Sports & Fitness':'Sports & Outdoors','Books & Stationery':'Books & Office','Toys & Games':'Toys & Games','Services & Plans':'Services'}
# Flipkart's historic 20K mirror contains malformed root "categories" that are
# actually individual product titles. Map only documented department labels.
FLIPKART_ROOTS={
 'Clothing':'Clothing','Jewellery':'Fashion Accessories','Footwear':'Footwear','Mobiles & Accessories':'Computer Accessories','Automotive':'Automotive','Home Decor & Festive Needs':'Home & Kitchen','Beauty and Personal Care':'Beauty & Personal Care','Home Furnishing':'Home & Kitchen','Kitchen & Dining':'Home & Kitchen','Computers':'Computer Accessories','Watches':'Watches','Baby Care':'Baby Care','Tools & Hardware':'Tools & Hardware','Toys & School Supplies':'Toys & Games','Pens & Stationery':'Books & Stationery','Bags, Wallets & Belts':'Fashion Accessories','Furniture':'Furniture','Sports & Fitness':'Sports & Fitness','Cameras & Accessories':'Cameras','Home Improvement':'Tools & Hardware','Health & Personal Care Appliances':'Beauty & Personal Care','Sunglasses':'Fashion Accessories','Gaming':'Gaming','Pet Supplies':'Pet Supplies','Home & Kitchen':'Home & Kitchen','Home Entertainment':'Other Electronics','eBooks':'Books & Stationery','Eyewear':'Fashion Accessories','Household Supplies':'Home & Kitchen','Food & Nutrition':'Groceries','Wearable Smart Devices':'Smartwatches','Automation & Robotics':'Other Electronics'}
DEPARTMENTS.update({'Automotive':'Automotive','Baby Care':'Baby & Kids','Tools & Hardware':'Home & Living','Gaming':'Electronics'})
RULES=PET+FASHION+ELECTRONICS+HOME
def slug(s):return re.sub(r'[^a-z0-9]+','-',str(s).casefold()).strip('-')
def key(s):return slug(s).replace('-','_')
def norm(s):return ' '.join(unicodedata.normalize('NFKC',str(s)).casefold().split())
def first(rules,title):
 for cat,typ,pattern in rules:
  if re.search(pattern,title,re.I):return cat,typ
 return None

def classify(p):
 title=p['name']; old=p['category']; source=p.get('source','')
 if source.lower().endswith('/promptcloudhq/flipkart-products'):
  cat=FLIPKART_ROOTS.get(old)
  if cat in ('Clothing','Footwear','Fashion Accessories','Watches'):
   choices=[r for r in FASHION if r[0]==cat or cat=='Watches' and r[1]=='Smartwatches']
   m=first(choices,title)
   cat,typ=m or (cat,{'Clothing':'Other Clothing','Footwear':'Shoes','Fashion Accessories':'Other Fashion','Watches':'Watches'}[cat])
  elif cat in ('Computer Accessories','Other Electronics','Cameras','Smartwatches'):
   # Restrict electronic inference to genuinely electronic source roots.
   m=first(ELECTRONICS,title);cat,typ=m or (cat,cat)
  elif cat in ('Home & Kitchen','Furniture'):
   m=first([r for r in HOME if r[0] in (cat,'Appliances')],title)
   cat,typ=m or (cat,cat)
  elif cat:typ=cat
  else:cat,typ=first(FASHION+ELECTRONICS+HOME,title) or ('Other','Unclassified')
 elif 'fashion-clothing-products-catalog' in source or (old=='Fashion & Accessories' and 'flipkart-products-dataset' not in source):
  match=first(FASHION,title)
  cat,typ=match or ('Fashion Accessories','Other Fashion')
 elif 'flipkart-products-dataset' in source:
  # Source categories are authoritative over ambiguous words such as "tablet" in grocery.
  sub=p.get('specs',{}).get('catalog_category') or old
  if sub=='Household Care|Pet Food':cat,typ=first(PET,title) or ('Pet Supplies','Pet Food')
  elif sub in GROCERY:cat,typ='Groceries',sub
  elif sub in PERSONAL:cat,typ='Beauty & Personal Care',sub
  elif sub in HOUSEHOLD:cat,typ='Home & Kitchen',sub
  elif sub in DEPARTMENTS:cat,typ=sub,sub
  elif old in GROCERY:cat,typ='Groceries',sub
  elif old in PERSONAL:cat,typ='Beauty & Personal Care',sub
  elif old in HOUSEHOLD:cat,typ='Home & Kitchen',sub
  elif old in DEPARTMENTS:cat,typ=old,sub
  else:cat,typ='Other',sub
 elif 'laptop-prices' in source:cat,typ='Laptops','Laptops'
 elif 'smartphone-specifications' in source:cat,typ='Smartphones','Smartphones'
 elif old in ('Smartphones','Laptops','Headphones') and not is_catalog_item(p):
  cat,typ='Computer Accessories','Device Accessories'
 elif old=='Smartphones':cat,typ='Smartphones','Smartphones'
 elif old=='Laptops':cat,typ='Laptops','Laptops'
 elif old=='Smartwatches':
  if re.search(r'\b(?:strap|band for|case for|cover for|screen protector)\b',title,re.I):cat,typ='Computer Accessories','Device Accessories'
  else:cat,typ='Smartwatches','Smartwatches'
 elif old=='Televisions' and re.search(r'\b(?:wall mount|remote control|tv stand|tv cover|tv bracket|tv cabinet)\b',title,re.I):cat,typ='Computer Accessories','Device Accessories'
 elif old in ('Televisions','Headphones','Appliances','Furniture','Computer Accessories','Other Electronics','Other'):
  match=first(ELECTRONICS+HOME+FASHION,title)
  cat,typ=match or (old,old if old!='Other' else 'Unclassified')
 else:cat,typ=old,old
 if cat=='Watches' and typ=='Smartwatches':cat='Smartwatches'
 # Prevent accessories, warranty services and incidental title mentions from becoming products of the wrong type.
 if not ('flipkart-products-dataset' in source or 'laptop-prices' in source or 'smartphone-specifications' in source):
  if re.search(r'\b(?:extended warranty|protection plan|warranty plan|accidental damage protection|insurance plan)\b',title,re.I):
   cat,typ='Services & Plans','Protection Plans'
  elif cat=='Televisions' and re.search(r'\b(?:stabilizer|voltage stabiliser|tv wall mount|tv remote|tv cover|set top box|tv stand)\b',title,re.I):
   cat,typ='Computer Accessories','TV Accessories'
  elif cat=='Televisions' and (re.search(r'\b(?:remote|wall mount|tv cover|tv stand|tv bracket|tv-out|cable|controller|plug|extension board|tv cabinet|screen protector)\b',title,re.I) and not re.search(r'\b\d+(?:\.\d+)?\s*(?:inch|inches)\b.*\b(?:smart tv|led tv|qled|oled|google tv)\b',title,re.I)):
   cat,typ='Computer Accessories','TV Accessories'
  elif cat=='Televisions' and not (re.search(r'\b(?:televisions?|smart tv|(?:led|oled|qled|lcd) tv|google tv|android tv|4k tv)\b',title,re.I) and re.search(r'\b(?:\d+(?:\.\d+)?\s*(?:inches|inch|cm)|[0-9]{2}["″])',title,re.I)):
   cat,typ='Computer Accessories','TV Accessories'
  elif cat=='Footwear' and re.search(r'\b(?:shoe repair|shoe polish|shoe rack|shoe cleaner|shoe adhesive|shoefix|shoe laces|shoe insoles)\b',title,re.I):
   cat,typ='Fashion Accessories','Footwear Accessories'
  elif cat=='Furniture' and re.search(r'\b(?:stapler|paper punch|paper weight|magazine holder|desk organizer|desk clock|desk essentials|table clock|desktop mount|table top elevator)\b',title,re.I):
   cat,typ='Books & Stationery','Office Accessories'
  elif cat=='Appliances' and re.search(r'\b(?:magnetic tape|fridge organization|fridge magnet|refrigerator cover|fridge cover|refrigerator stand)\b',title,re.I):
   cat,typ='Home & Kitchen','Appliance Accessories'
  elif cat=='Appliances' and re.search(r'\b(?:connector|converter plug|multiplug|smart plug|extension board|socket|plug top|converter plugs)\b',title,re.I):
   cat,typ='Computer Accessories','Power Accessories'
  elif cat=='Appliances' and typ=='Appliances' and not re.search(r'\b(?:fan|heater|iron|kettle|geyser|purifier|oven|dryer|cooktop|conditioner|washing machine|refrigerator)\b',title,re.I):
   cat,typ='Other','Unclassified'
  elif cat=='Watches' and re.search(r'\b(?:smartwatch|smart watch|bluetooth calling|health tracking)\b',title,re.I):
   cat,typ='Smartwatches','Smartwatches'
 department=DEPARTMENTS.get(cat,'Other')
 # Keep type and subcategory distinct, and source's finer subdivisions when known.
 sub=typ if typ!=cat else {'Laptops':'Portable Computers','Smartphones':'Mobile Phones','Televisions':'TV & Display','Smartwatches':'Wearables','Watches':'Wristwatches','Headphones':'Personal Audio'}.get(cat,cat)
 return department,cat,sub,typ

COLORS=r'black|white|navy blue|sky blue|blue|grey|gray|silver(?:-toned)?|gold(?:-toned)?|rose gold|red|green|pink|beige|brown|maroon|burgundy|purple|orange|yellow|teal|cream|ivory|multicolou?red|tan|olive|off-white'
MATERIALS=r'cotton|polyester|linen|silk|leather|synthetic|suede|mesh|denim|wool|viscose|rayon|nylon|stainless steel|ceramic|rubber|wood|plastic|canvas|velvet|crepe'
# Map known structured source columns to common units; preserve unknown keys.
ALIASES={'color':'colour','primarycolor':'colour','cpu_name':'processor','gpu_name':'graphics_card','os':'operating_system','ram_gb':'ram_gb','storage_gb':'storage_gb','screen_size_inches':'screen_inches','refresh_rate_hz':'refresh_rate_hz','battery_info':'battery','pack_size':'pack_size','primary_use_case':'use_case','manufacturer':'manufacturer','model_number':'model','size':'size','review_count':'review_count'}
UNIT={'ram_gb':'GB','storage_gb':'GB','screen_inches':'in','refresh_rate_hz':'Hz','battery_mah':'mAh','charging_w':'W','weight_kg':'kg','capacity_l':'L','power_w':'W','rear_camera_mp':'MP','front_camera_mp':'MP','net_weight_g':'g','quantity_ml':'ml','battery_life_h':'h'}
# Values below are extracted verbatim; conversions only for unambiguous units.
def unit_for(k):
 return UNIT.get(k) or next((u for suffix,u in [('_cm','cm'),('_mm','mm'),('_kg','kg'),('_gb','GB'),('_tb','TB'),('_ml','ml'),('_g','g'),('_hz','Hz'),('_w','W'),('_mah','mAh'),('_inch','in')] if k.endswith(suffix)),None)
def extract(p,cat,typ):
 out={}; title=p['name']
 def put(k,v,source='title',raw=None):
  v=' '.join(str(v or '').split())
  if not v or norm(v) in ('unknown','nan','none','null','not available','n/a','-'):return
  num=None;u=unit_for(k)
  if u:
   try:num=float(v)
   except ValueError:
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*'+re.escape(u),v,re.I)
    if not m:return
    num=float(m[1])
   if not 0<num<1e7:return
   if k=='refresh_rate_hz' and num<20:return
   if k=='screen_inches' and num<1:return
   v=str(int(num)) if num.is_integer() else str(num)
  value={'value':v,'number':num,'unit':u,'raw':str(raw if raw is not None else v),'evidence':source}
  if k not in out:out[k]=value
 def grab(k,pattern,text=title,source='title',transform=None):
  m=re.search(pattern,text,re.I)
  if m:put(k,transform(m) if transform else m.group(1),source,m.group(0))
 def word(k,pattern,text=title):grab(k,r'\b('+pattern+r')\b',text)
 for k,v in p.get('specs',{}).items():
  k=ALIASES.get(key(k),key(k))
  if k in ('catalog_category','review_count'):continue
  if k=='ram' and cat=='Smartphones':continue
  put(k,v,'source column',v)
 # Extract structured phone measurements, keeping original source text.
 specs=p.get('specs',{})
 if cat in ('Laptops','Smartphones','Tablets'):
  if cat=='Smartphones':
   grab('ram_gb',r'(\d+(?:\.\d+)?)\s*GB\s*RAM',specs.get('ram',''),'source column')
   grab('storage_gb',r'(\d+(?:\.\d+)?)\s*GB\s*(?:inbuilt|storage|ROM)',specs.get('ram',''),'source column')
  grab('ram_gb',r'(\d+(?:\.\d+)?)\s*GB\s*RAM')
  grab('storage_gb',r'(\d+(?:\.\d+)?)\s*(GB|TB)\s*(?:SSD|HDD|ROM|storage|inbuilt)',transform=lambda m:float(m[1])*(1024 if m[2].lower()=='tb' else 1))
  if cat=='Smartphones':grab('storage_gb',r'\((\d+)\s*GB\)')
  word('storage_type',r'SSD|HDD|eMMC')
  # If inherited laptop values explicitly conflict with title measurements, remove them as uncertain.
  if cat=='Laptops':
   m=re.search(r'\b(\d+)\s*GB\s*(?:RAM|DDR[345]|/(?=\s*\d))',title,re.I)
   if m and 'ram_gb' in out and int(m[1])!=out['ram_gb']['number']:out.pop('ram_gb')
 if cat in ('Smartphones','Tablets','Laptops','Televisions'):
  for text,source in [(specs.get('display',''),'source column'),(title,'title')]:
   grab('screen_inches',r'(\d+(?:\.\d+)?)\s*(?:inches|inch|["″])',text,source)
   grab('refresh_rate_hz',r'(\d+)\s*Hz\b',text,source)
   grab('resolution',r'\b(\d{3,4}\s*[x×]\s*\d{3,4}|8K|4K|QHD|Full HD|FHD|HD Ready)\b',text,source)
   grab('display_type',r'\b(AMOLED|OLED|QLED|LED|LCD|IPS)\b',text,source)
 if cat in ('Smartphones','Tablets','Smartwatches','Headphones','Laptops'):
  for text,source in [(specs.get('battery',''),'source column'),(title,'title')]:
   grab('battery_mah',r'(\d+)\s*mAh\b',text,source)
   grab('charging_w',r'(\d+)\s*W\s*(?:fast )?charg',text,source)
  grab('battery_life',r'(\d+(?:\.\d+)?\s*(?:hours?|hrs?|days?)\s*(?:battery life|playtime|playback))')
  grab('battery_life_h',r'(\d+(?:\.\d+)?)\s*(hours?|hrs?|days?)\s*(?:battery life|playtime|playback)',transform=lambda m:float(m[1])*(24 if m[2].lower().startswith('day') else 1))
 if cat in ('Smartphones','Tablets','Laptops','Televisions','Watches','Smartwatches','Appliances','Headphones'):
  grab('model',r'\bmodel(?: no\.?| number)?\s*[:#-]\s*([A-Za-z0-9][A-Za-z0-9/-]{2,30})\b')
 if cat=='Smartphones':
  grab('model',r'\b(iPhone\s*\d{1,2}(?:\s*(?:Pro Max|Pro|Plus|Mini|e))?|Galaxy\s+[A-Z]\d{1,3}(?:\s+(?:Ultra|Plus|FE))?)\b')
  grab('rear_camera_mp',r'(\d+)\s*MP(?:\s*\+\s*\d+\s*MP)*[^&]*?Rear',specs.get('camera',''),'source column')
  grab('front_camera_mp',r'(\d+)\s*MP\s*Front',specs.get('camera',''),'source column')
  text=specs.get('sim','')+' '+title
  if re.search(r'\b5G\b',text,re.I):put('network','5G','source column or title','5G')
  elif re.search(r'\b4G\b',text,re.I):put('network','4G','source column or title','4G')
 if cat in ('Clothing','Footwear','Watches','Fashion Accessories','Furniture','Smartphones','Tablets','Headphones','Smartwatches','Appliances'):
  # Existing primary colour takes precedence over title; variants are not inferred.
  if 'colour' not in out:
   pattern=r'\b('+COLORS+r')\b'
   # On phones, colour commonly follows the model/storage in a parenthesis or dash.
   if cat=='Smartphones':grab('colour',r'(?:[-(,]\s*)('+COLORS+r')\b')
   else:grab('colour',pattern)
 if cat in ('Clothing','Footwear','Fashion Accessories','Watches','Furniture'):
  word('material',MATERIALS)
 if cat in ('Clothing','Footwear','Fashion Accessories','Watches'):
  word('gender',r'unisex|women|men|boys|girls|kids')
  grab('size',r'\bsize\s*[: -]?\s*(XXXL|XXL|XL|XS|S|M|L|\d+(?:\.\d+)?)\b')
  word('pattern',r'printed|striped|checked|solid|floral|embroidered|woven|polka dot|colourblocked')
  word('occasion',r'casual|formal|party|festive|sports|running')
 if cat=='Clothing':
  grab('fit',r'\b(slim fit|regular fit|relaxed fit|tailored fit|skinny fit|loose fit)\b')
  grab('neck_type',r'\b(round neck|v-neck|crew neck|polo collar|turtleneck|boat neck)\b')
  grab('sleeve_type',r'\b(full sleeve|long sleeve|short sleeve|sleeveless|half sleeve)\b')
 if cat=='Footwear':
  grab('size',r'\b(?:UK|US|EU)\s*[-:]?\s*(\d+(?:\.\d+)?)\b')
  grab('size_system',r'\b(UK|US|EU)\s*[-:]?\s*\d+')
  word('closure_type',r'lace-up|slip-on|velcro|buckle')
  grab('sole_material',r'\b(rubber|EVA|PU|TPR)\s+sole\b')
 if cat in ('Watches','Smartwatches'):
  word('watch_type',r'analogue|analog|digital|smartwatch')
  grab('dial_colour',r'\b('+COLORS+r')\s+dial\b')
  grab('strap_material',r'\b(leather|silicone|stainless steel|metal|nylon)\s+strap\b')
  word('movement_type',r'quartz|automatic|solar')
 if cat=='Televisions':
  word('smart_tv',r'Smart TV|Google TV|Android TV')
  word('connectivity',r'Wi-Fi|Bluetooth|HDMI')
 if cat=='Headphones':
  word('connection_type',r'wireless|wired|bluetooth')
  word('noise_cancellation',r'active noise cancellation|noise cancellation|ANC')
  grab('driver_size',r'(\d+\s*mm)\s*drivers?')
 if cat=='Appliances':
  grab('capacity_l',r'(\d+(?:\.\d+)?)\s*(?:litres?|liters?|L)\b')
  grab('power_w',r'(\d+)\s*(?:watts?|W)\b')
  grab('energy_rating',r'\b([1-5]\s*star)\b')
 if cat in ('Groceries','Beauty & Personal Care','Pet Supplies'):
  for text,source in [(specs.get('pack_size',''),'source column'),(title,'title')]:
   grab('net_weight_g',r'(\d+(?:\.\d+)?)\s*(kg|g|gm|grams?)\b',text,source,lambda m:float(m[1])*(1000 if m[2].lower()=='kg' else 1))
   grab('quantity_ml',r'(\d+(?:\.\d+)?)\s*(ml|litres?|liters?|l)\b',text,source,lambda m:float(m[1])*(1 if m[2].lower()=='ml' else 1000))
 if cat=='Beauty & Personal Care':
  word('skin_type',r'oily skin|dry skin|sensitive skin|all skin types|combination skin')
  word('hair_type',r'dry hair|oily hair|curly hair|damaged hair')
 if cat=='Furniture':grab('dimensions',r'(\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?(?:\s*[x×]\s*\d+(?:\.\d+)?)?\s*(?:cm|mm|inches))')
 if cat not in ('Groceries','Beauty & Personal Care','Pet Supplies'):grab('warranty',r'(\d+\s*(?:years?|months?)\s+(?:manufacturer.?s?\s+)?warranty)')
 # Conflicting evidence remains in source payload and human-review queue, not searchable facts.
 if 'Title RAM conflicts with source RAM' in quality_flags(p):out.pop('ram_gb',None)
 # Data supplied in future imports can add unforeseen attributes.
 return out

def quality_flags(p):
 flags=[];specs=p.get('specs',{})
 if p.get('category')=='Laptops':
  for k,minimum in [('screen_size_inches',1),('refresh_rate_hz',20)]:
   v=specs.get(k)
   try:
    if v is not None and float(v)<minimum:flags.append('Implausible source '+k+' (excluded from normalized features)')
   except (ValueError,TypeError):pass
  m=re.search(r'\b(\d+)\s*GB\s*(?:RAM|DDR[345]|/)',p['name'],re.I)
  try:
   if m and specs.get('ram_gb') and int(m[1])!=float(specs['ram_gb']):flags.append('Title RAM conflicts with source RAM')
  except (ValueError,TypeError):pass
 return flags
