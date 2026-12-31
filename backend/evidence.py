"""Owner-imported source evidence; no scraping, invented reviews, or inferred fit.
Image similarity uses the legacy colour/layout matcher or an optional operator-built
CLIP index; neither establishes exact SKU identity.
"""
import base64,binascii,hashlib,io,json,math,re
from pathlib import Path
from collections import Counter
from typing import Annotated,Literal
from PIL import Image,ImageOps
from pydantic import BaseModel,ConfigDict,Field,model_validator
from backend import master,visual
from backend.evidence_policy import access
from backend.review_intelligence import analyze
from backend.chatbot_experience import annotate_review_payload,image_confidence

MODEL='rgb-grid-hist-v1'
MAX_IMAGES=10000
MEASUREMENTS=('foot_length','chest','waist','hip','inseam','shoulder')
ID=Annotated[str,Field(min_length=1,max_length=150)]
Text=Annotated[str,Field(min_length=1,max_length=2000)]
Measure=Annotated[float,Field(gt=0,le=300,allow_inf_nan=False)]
class Source(BaseModel):
 model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
 product_id:ID
 source_url:Text
 license:Annotated[str,Field(min_length=1,max_length=200)]
 author:Annotated[str,Field(min_length=1,max_length=200)]
 @model_validator(mode='after')
 def url(self):
  if not master.safeurl(self.source_url):raise ValueError('HTTPS evidence source required')
  return self
class ImageSource(Source):
 file:Annotated[str,Field(min_length=1,max_length=500)]
class ImageLink(Source):
 image_url:Text
 @model_validator(mode='after')
 def image_url_valid(self):
  if not master.safeurl(self.image_url):raise ValueError('HTTPS product image URL required')
  return self
class ReviewSource(Source):
 review_text:Annotated[str,Field(min_length=1,max_length=4000)]
class ReviewBundleSource(Source):
 review_text:Annotated[str,Field(min_length=1,max_length=16000)]
 reported_ids:Annotated[int,Field(ge=2,le=1000)]
class CompatibilitySource(Source):
 accessory_id:ID
 status:Literal['compatible','incompatible']
 evidence:Text
 @model_validator(mode='after')
 def pair(self):
  if self.product_id==self.accessory_id:raise ValueError('Two distinct product IDs required')
  return self
class SizeRow(BaseModel):
 model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
 size:Annotated[str,Field(min_length=1,max_length=40)]
 ranges:dict[Literal['foot_length','chest','waist','hip','inseam','shoulder'],tuple[Measure,Measure]]=Field(min_length=1,max_length=6)
 @model_validator(mode='after')
 def ranges_valid(self):
  if any(a>b for a,b in self.ranges.values()):raise ValueError('Reversed measurement range')
  return self
class SizeSource(Source):
 scope:Literal['product_specific','brand_guidance']='product_specific'
 size_system:Annotated[str,Field(min_length=1,max_length=40)]
 measurement_type:Literal['body','foot']
 unit:Literal['cm']
 rows:list[SizeRow]=Field(min_length=1,max_length=40)
 @model_validator(mode='after')
 def layout(self):
  keys=set(self.rows[0].ranges)
  if any(set(r.ranges)!=keys for r in self.rows):raise ValueError('All sizes must specify the same measurements')
  if len(set(r.size.casefold() for r in self.rows))!=len(self.rows):raise ValueError('Duplicate sizes')
  if self.measurement_type=='foot' and keys!={'foot_length'}:raise ValueError('Foot charts must use foot_length')
  if self.measurement_type=='body' and 'foot_length' in keys:raise ValueError('Body charts cannot include foot length')
  return self
class Manifest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 images:list[ImageSource]=Field(default_factory=list,max_length=1000)
 image_links:list[ImageLink]=Field(default_factory=list,max_length=10000)
 reviews:list[ReviewSource]=Field(default_factory=list,max_length=10000)
 review_bundles:list[ReviewBundleSource]=Field(default_factory=list,max_length=10000)
 compatibility:list[CompatibilitySource]=Field(default_factory=list,max_length=10000)
 size_charts:list[SizeSource]=Field(default_factory=list,max_length=1000)

_ready_cache={}
def ready():
 key=master._db_key()
 if _ready_cache.get(key):return True
 try:
  with master.transaction(readonly=True) as c:ok=bool(master.q(c,'SELECT version FROM v3_schema_version WHERE version=?',('2',)).fetchone())
 except Exception:return False
 if ok:_ready_cache[key]=True
 return ok

def counts():
 if not ready():return {'images':0,'image_links':0,'reviews':0,'review_bundles':0,'compatibility':0,'size_charts':0}
 with master.transaction() as c:
  return {key:sum(n for lic,n in master.q(c,'SELECT license,COUNT(*) FROM '+table+' GROUP BY license').fetchall() if access(lic,factual_chart=key=='size_charts')) for key,table in [('images','evidence_images'),('image_links','evidence_image_links'),('reviews','evidence_reviews'),('review_bundles','evidence_review_bundles'),('compatibility','evidence_compatibility'),('size_charts','evidence_size_charts')]}

def image_data(raw,mime=None):
 if not raw or len(raw)>2_000_000:raise ValueError('Image must be at most 2 MB')
 try:
  with Image.open(io.BytesIO(raw)) as im:
   m={'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp'}.get(im.format)
   if not m or (mime and m!=mime) or im.width*im.height>16_000_000 or getattr(im,'is_animated',False):raise ValueError('Unsupported image')
   im.verify()
  with Image.open(io.BytesIO(raw)) as im:
   # Strip metadata, EXIF and arbitrary embedded payloads before serving images.
   im=ImageOps.exif_transpose(im).convert('RGB')
   im.thumbnail((1200,1200))
   sample=im.resize((8,8))
   # Spatial colour plus 8-bin/channel histogram. No claim of semantic identity.
   pixels=list(sample.get_flattened_data()) if hasattr(sample,'get_flattened_data') else list(sample.getdata())
   grid=[v/255 for pix in pixels for v in pix]
   hist=[0.0]*24
   for pix in pixels:
    for i,v in enumerate(pix):hist[i*8+min(7,v//32)]+=1/64
   out=io.BytesIO();im.save(out,format='JPEG',quality=85,optimize=True)
   return out.getvalue(),grid+hist
 except Exception as e:raise ValueError('Invalid or unsupported image') from e

def _hash(*parts):return hashlib.sha256('\x1f'.join(parts).encode()).hexdigest()
def import_manifest(manifest,root):
 """Atomic, idempotent import; IDs must resolve to existing catalog products.
 Source authorization and exact product matching are the data owner's responsibility.
 """
 if not ready():raise ValueError('Apply V3 evidence migration first')
 root=Path(root).resolve()
 prepared=[];total_bytes=0
 for item in manifest.images:
  path=(root/item.file).resolve()
  if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>2_000_000:raise ValueError('Invalid evidence image path or size')
  total_bytes+=path.stat().st_size
  if total_bytes>50_000_000:raise ValueError('Image batch exceeds 50 MB; split manifest into smaller batches')
  original=path.read_bytes();raw,vec=image_data(original)
  digest=hashlib.sha256(original).hexdigest()
  prepared.append((item,_hash(item.product_id,digest),digest,base64.b64encode(raw).decode(),master.j(vec)))
 stamp=master.now()
 with master.transaction() as c:
  ids={x.product_id for x in [*manifest.images,*manifest.image_links,*manifest.reviews,*manifest.review_bundles,*manifest.compatibility,*manifest.size_charts]}|{x.accessory_id for x in manifest.compatibility}
  for pid in ids:
   if not master.q(c,'SELECT 1 FROM product_classifications WHERE product_id=?',(pid,)).fetchone():raise ValueError('Evidence references unknown catalog ID: '+pid)
  for item,i,h,raw,vec in prepared:
   master.q(c,'INSERT INTO evidence_images VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',(i,item.product_id,item.source_url,item.license,item.author,'image/jpeg',raw,vec,h,stamp))
  for x in manifest.image_links:
   master.q(c,'INSERT INTO evidence_image_links VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',(x.product_id,x.image_url,x.source_url,x.license,x.author,stamp))
  for x in manifest.reviews:
   master.q(c,'INSERT INTO evidence_reviews VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',(_hash(x.product_id,x.review_text),x.product_id,x.source_url,x.license,x.author,x.review_text,stamp))
  for x in manifest.review_bundles:
   master.q(c,'INSERT INTO evidence_review_bundles VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',(_hash(x.product_id,x.review_text),x.product_id,x.source_url,x.license,x.author,x.review_text,x.reported_ids,stamp))
  for x in manifest.compatibility:
   a,b=sorted([x.product_id,x.accessory_id])
   master.q(c,'INSERT INTO evidence_compatibility VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(product_id,accessory_id) DO UPDATE SET status=excluded.status,source_url=excluded.source_url,license=excluded.license,author=excluded.author,evidence=excluded.evidence,imported_at=excluded.imported_at',(a,b,x.status,x.source_url,x.license,x.author,x.evidence,stamp))
  for x in manifest.size_charts:
   chart=x.model_dump(include={'size_system','measurement_type','unit','scope','rows'})
   master.q(c,'INSERT INTO evidence_size_charts VALUES (?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET source_url=excluded.source_url,license=excluded.license,author=excluded.author,chart=excluded.chart,imported_at=excluded.imported_at',(x.product_id,x.source_url,x.license,x.author,master.j(chart),stamp))
  if master.q(c,'SELECT COUNT(*) FROM evidence_images').fetchone()[0]>MAX_IMAGES:raise ValueError('Visual index capacity exceeded; configure a larger index before importing')
 master.clear_cache()
 return counts()

_attach_probe={'at':0.0,'has_images':None,'db':None}
def attach_images(products):
 if not products:return products
 # Probe results cached 60s: attach_images runs on every search/chat
 # page and the ready/empty checks were 3 DB round-trips per call.
 import time as _time
 now=_time.monotonic()
 import os as _os,hashlib as _hashlib
 db=(_os.getenv('SQLITE_FILE',''),_hashlib.sha256(_os.getenv('DATABASE_URL','').encode()).hexdigest())
 if _attach_probe['db']==db and _attach_probe['has_images'] is False and now-_attach_probe['at']<60:
  return products
 if not ready():
  _attach_probe.update(at=now,has_images=False,db=db);return products
 with master.transaction() as c:
  if not master.q(c,'SELECT 1 FROM evidence_images LIMIT 1').fetchone() and not master.q(c,'SELECT 1 FROM evidence_image_links LIMIT 1').fetchone():
   _attach_probe.update(at=now,has_images=False,db=db);return products
  _attach_probe.update(at=now,has_images=True,db=db)
  lookup={p['id']:p for p in products}
  ids=list(lookup)
  for i in range(0,len(ids),400):
   batch=ids[i:i+400]
   for pid,image_id,url,license_,author in master.q(c,'SELECT product_id,id,source_url,license,author FROM evidence_images WHERE product_id IN ('+','.join('?' for _ in batch)+') ORDER BY id',batch).fetchall():
    if not access(license_):continue
    p=lookup[pid];path='/api/v3/images/'+image_id
    p.setdefault('image_evidence',[]).append({'image':path,'source_url':url,'license':license_,'author':author})
    if path not in p['images']:p['images'].append(path)
    p['image']=p['images'][0]
   for pid,path,url,license_,author in master.q(c,'SELECT product_id,image_url,source_url,license,author FROM evidence_image_links WHERE product_id IN ('+','.join('?' for _ in batch)+') ORDER BY image_url',batch).fetchall():
    if not access(license_):continue
    p=lookup[pid]
    p.setdefault('image_evidence',[]).append({'image':path,'source_url':url,'license':license_,'author':author,'kind':'source_url_not_indexed'})
    if path not in p['images']:p['images'].append(path)
    p['image']=p['images'][0]
 return products

def get_image(image_id):
 if not ready():return None
 with master.transaction() as c:
  row=master.q(c,'SELECT mime,image_base64,license FROM evidence_images WHERE id=?',(image_id,)).fetchone()
 return (row[0],base64.b64decode(row[1])) if row and access(row[2]) else None

def search_image(encoded,mime,criteria=None):
 if len(encoded)>2_800_000:raise ValueError('Image must be at most 2 MB')
 try:raw=base64.b64decode(encoded,validate=True)
 except (ValueError,binascii.Error):raise ValueError('Invalid image encoding')
 _,vec=image_data(raw,mime)
 if not ready():rows=[]
 else:
  with master.transaction() as c:rows=master.q(c,'SELECT id,product_id,descriptor,license,sha256 FROM evidence_images LIMIT ?',(MAX_IMAGES+1,)).fetchall()
 rows=[r for r in rows if access(r[3])]
 if not rows:return {'status':'blocked','products':[],'message':'Image validated, but no permitted catalog images are indexed. Describe the item to search by text.'}
 if len(rows)>MAX_IMAGES:raise ValueError('Visual index exceeds supported capacity')
 scores=visual.similarities(raw,rows)
 model=visual.MODEL if scores is not None else MODEL
 best={}
 for image_id,pid,data,license_,digest in rows:
  if not access(license_):continue
  emb=json.loads(data)
  if len(emb)!=len(vec):continue
  distance=.7*sum(abs(a-b) for a,b in zip(vec[:192],emb[:192]))/192+.3*sum(abs(a-b) for a,b in zip(vec[192:],emb[192:]))/6
  score=max(0,min(1,scores[image_id])) if scores is not None else max(0,1-distance)
  best[pid]=max(best.get(pid,0),score)
 ranked=[(pid,score) for pid,score in sorted(best.items(),key=lambda x:(-x[1],x[0])) if score>=(.60 if scores is not None else .65)]
 matches=[];seen=set()
 for i in range(0,len(ranked),100):
  batch=ranked[i:i+100]
  eligible={p['id']:p for p in master.all_matches(criteria or {},[pid for pid,_ in batch])}
  for pid,score in batch:
   p=eligible.get(pid)
   if not p or p['fingerprint'] in seen:continue
   p['visual_similarity']=round(score,3);p['visual_confidence']=image_confidence(score,model);matches.append(p);seen.add(p['fingerprint'])
   if len(matches)==5:break
  if len(matches)==5:break
 return {'status':'available','products':matches,'model':model,'confidence':image_confidence(matches[0]['visual_similarity'],model,(matches[0]['visual_similarity']-matches[1]['visual_similarity']) if len(matches)>1 else None) if matches else image_confidence(None,model),'message':('Visual resemblance using CLIP image embeddings; shared or similar photographs do not confirm an exact SKU. Historical catalog prices.' if scores is not None else 'Visual resemblance based on recorded images (colour and layout, not product identification). Historical catalog prices.') if matches else 'No visually similar indexed products match your filters.'}

# Extractive evidence: distinct reviews, not generated sentiment or fabricated quotes.
def reviews(pid):
 p=master.get_product(pid)
 if not p:raise KeyError(pid)
 base={'rating':p['rating'],'review_count':p['review_count']}
 rows=[];bundles=[];individuals=[]
 if ready():
  with master.transaction() as c:
   allowed=[lic for lic, in master.q(c,'SELECT DISTINCT license FROM evidence_reviews WHERE product_id=?',(pid,)).fetchall() if access(lic)]
   if allowed:
    pred='product_id=? AND license IN ('+','.join('?' for _ in allowed)+')';params=[pid,*allowed]
    n=master.q(c,'SELECT COUNT(*) FROM evidence_reviews WHERE '+pred,params).fetchone()[0]
    individuals=master.q(c,'SELECT id,review_text,source_url FROM evidence_reviews WHERE '+pred+' ORDER BY id LIMIT 500',params).fetchall()
    rows=[(text,url) for _,text,url in individuals]
   else:n=0
   allowed=[lic for lic, in master.q(c,'SELECT DISTINCT license FROM evidence_review_bundles WHERE product_id=?',(pid,)).fetchall() if access(lic)]
   if allowed:
    bundles=master.q(c,'SELECT review_text,source_url,reported_ids FROM evidence_review_bundles WHERE product_id=? AND license IN ('+','.join('?' for _ in allowed)+') ORDER BY id LIMIT 50',[pid,*allowed]).fetchall()
 else:n=0
 from backend.review_rank import read_summary
 precomputed=read_summary(pid)
 if not rows and not bundles and precomputed and precomputed.get('analyzed_reviews',0):
  return annotate_review_payload({**base,'status':'available','summary':None,'intelligence':precomputed,'imported_review_count':precomputed['analyzed_reviews'],'analyzed_review_count':precomputed['analyzed_reviews'],'message':'Summary of authorized individual review evidence. Cue patterns are not proof of authenticity; original contract-restricted text is not redistributed.'})
 if not rows and not bundles:return annotate_review_payload({**base,'status':'blocked','summary':None,'intelligence':analyze([]),'message':'Genuine review text is not present for this product in the permitted catalogue. Recorded rating and review count (if present) are historical catalog fields, not a review summary.'})
 groups={'fit':r'\b(?:fit|size|sizing|tight|loose)\b','battery':r'\b(?:battery|charging|charge)\b','build quality':r'\b(?:build|durability|material|quality)\b','comfort':r'\b(?:comfort|comfortable|uncomfortable)\b','delivery':r'\b(?:delivery|packaging|shipping)\b','performance':r'\b(?:performance|speed|slow|fast|lag)\b','value':r'\b(?:price|value|expensive|cheap)\b','display':r'\b(?:display|screen|picture)\b','sound':r'\b(?:sound|audio|volume)\b'}
 themes=[]
 for label,pattern in groups.items():
  matching=[(t,url) for t,url in rows if re.search(pattern,t,re.I)]
  if matching:themes.append({'theme':label,'mentions':len(matching),'recurring':len(matching)>=2,'examples':[{'excerpt':t[:180],'source_url':url} for t,url in matching[:2]]})
 themes.sort(key=lambda x:-x['mentions'])
 # Only quote reviews with explicit praise/complaint cue phrases; no inferred sentiment.
 praise=r'\b(?:works well|great quality|excellent|very comfortable|good value|fits well|highly recommend)\b'
 complaint=r'\b(?:does not work|doesn.t work|poor quality|too tight|too loose|uncomfortable|battery drains|not worth|disappointed|broke|defective)\b'
 def cited(pattern,positive=False):
  def has_cue(t):
   for m in re.finditer(pattern,t,re.I):
    prefix=t[max(0,m.start()-45):m.start()]
    if positive and re.search(r"\b(?:not|never|hardly|isn.t|wasn.t|don.t|doesn.t|no)\b[^.!?;]{0,36}$",prefix,re.I):continue
    return True
   return False
  matches=[(t,u) for t,u in rows if has_cue(t)]
  return {'mentions':len(matches),'examples':[{'excerpt':t[:180],'source_url':u} for t,u in matches[:3]]}
 statements={'praise_cues':cited(praise,positive=True),'complaint_cues':cited(complaint)}
 aggregate_themes=[]
 for label,pattern in groups.items():
  hits=[(t,u) for t,u,_ in bundles if re.search(pattern,t,re.I)]
  if hits:aggregate_themes.append({'theme':label,'source_bundle_mentions':len(hits),'examples':[{'excerpt':t[:180],'source_url':u} for t,u in hits[:1]]})
 aggregate={'source_bundle_count':len(bundles),'themes':aggregate_themes,'note':'Source concatenates reviews without reliable text boundaries. Bundle mentions are not counts of individual reviews; no sentiment prevalence can be established.'} if bundles else None
 return annotate_review_payload({**base,'status':'available','intelligence':precomputed or {k:v for k,v in analyze(individuals).items() if k!='audit'},'aggregate_review_evidence':aggregate,'imported_review_count':n,'analyzed_review_count':len(rows),'summary':themes,'statements':statements,'sample':[{'excerpt':t[:180],'source_url':u} for t,u in rows[:3]],'message':('Imported source includes concatenated review content; individual review boundaries are unknown. ' if bundles else '')+'Themes and excerpts from imported review evidence; mentions are not verified sentiment or representative of all customers.'+(' Limited individual review evidence.' if len(rows)<5 else '')})

def compatibility(a,b):
 if ready():
  with master.transaction() as c:
   row=master.q(c,'SELECT status,evidence,source_url,author,license FROM evidence_compatibility WHERE product_id=? AND accessory_id=?',tuple(sorted([a,b]))).fetchone()
  if row and access(row[4]):return {'status':row[0],'message':row[1],'source_url':row[2],'author':row[3],'license':row[4],'note':'Source-reported compatibility; verify exact variant before purchase.'}
 # Narrow source-title evidence: exact Apple iPhone model and explicit case-for claim.
 # This reports the original listing claim, never independently verified compatibility.
 ps=master.all_matches({},[a,b])
 pattern=r'iphone\s+(?:1[1-7])(?:\s+(?:pro\s+max|pro|plus|mini))?(?![\w])'
 for device,accessory in (ps,ps[::-1]) if len(ps)==2 else ():
  dn=device['name'].lower();an=accessory['name'].lower()
  if device['category']!='Smartphones' or not re.match(r'^apple iphone\s',dn) or not re.search(r'\b(?:case|cover)\b',an):continue
  if re.search(r'\b(?:not|except|incompatible|universal)\b',an):continue
  dm=re.match(r'^apple ('+pattern+r')',dn)
  if not dm or re.match(r'\s+(?:ultra|air|e|se)\b',dn[dm.end():]):continue
  targets=[m.group(1) for m in re.finditer(r'\b(?:case(?: cover)?|cover(?: case)?)\s+for\s+('+pattern+r')',an)]
  if dm.group(1) in targets:
   return {'status':'catalog_claim','message':'The historical accessory title explicitly lists this iPhone model. This is not manufacturer-verified compatibility. Confirm the exact model before buying.','source_url':accessory.get('product_url') or accessory['source_url'],'evidence':accessory['name'],'note':'Dataset listing claim only.'}
 return {'status':'unknown','message':'No verified compatibility record. Check exact model, dimensions, connector and manufacturer instructions.'}

def size_assistance(pid,measurements=None):
 p=master.get_product(pid)
 if not p:raise KeyError(pid)
 base={'recorded_size':p['specs'].get('size'),'size_system':p['specs'].get('size_system')}
 row=None
 if ready():
  with master.transaction() as c:row=master.q(c,'SELECT chart,source_url,author,license FROM evidence_size_charts WHERE product_id=?',(pid,)).fetchone()
 if not row or not access(row[3],factual_chart=True):return {**base,'status':'unknown','message':'No verified product-specific size chart is available. No fit can be recommended.'}
 chart=json.loads(row[0]);keys=list(chart['rows'][0]['ranges'])
 base.update({'scope':chart.get('scope','product_specific'),'chart':chart,'source_url':row[1],'author':row[2],'license':row[3],'required_measurements':keys})
 if measurements is None or not set(keys).issubset(measurements):return {**base,'status':'measurements_required','message':'Enter the required measurements in centimetres using the source chart instructions.'}
 sizes=[r['size'] for r in chart['rows'] if all(r['ranges'][k][0]<=measurements[k]<=r['ranges'][k][1] for k in keys)]
 if chart.get('scope')=='brand_guidance':
  hint='Official brand-level '+chart['size_system']+' guide; not a product-specific fit or availability claim.'
  if not sizes and keys==['foot_length']:
   x=measurements['foot_length'];points=sorted((r['ranges']['foot_length'][0],r['size']) for r in chart['rows'])
   below=[p for p in points if p[0]<x];above=[p for p in points if p[0]>x]
   if below and above:
    return {**base,'status':'between_sizes','matching_chart_sizes':[],'adjacent_chart_sizes':[below[-1][1],above[0][1]],'message':'Measurement falls between published reference sizes '+below[-1][1]+' and '+above[0][1]+'. '+hint}
  return {**base,'status':'matched' if sizes else 'no_match','matching_chart_sizes':sizes,'message':('Published reference size: '+', '.join(sizes)+'. ' if sizes else 'No published reference point matches. ')+hint}
 # Chart match is not a claim of product availability or fit.
 return {**base,'status':'matched' if sizes else 'no_match','matching_chart_sizes':sizes,'message':('Chart-matching sizes: '+', '.join(sizes)+'. ' if sizes else 'No chart size matches all measurements. ')+'Availability and fit are not guaranteed; confirm the exact variant with the seller.'}
