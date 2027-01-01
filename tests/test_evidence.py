"""Synthetic fixtures only, isolated from actual Kaggle records and production."""
import base64,io,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from PIL import Image
from fastapi.testclient import TestClient
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from backend import master,evidence,v3,auth
from backend.catalog import ingest
from backend.main import app
from test_v3 import row

def pid(n):return f'{n:024x}'
def png(color):
 b=io.BytesIO();Image.new('RGB',(12,12),color).save(b,format='PNG');return b.getvalue()
def source(n):return {'product_id':pid(n),'source_url':'https://example.test/isolated-fixture','author':'TEST ONLY','license':'CC0 (test fixture only)'}
class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':str(self.root/'db.sqlite'),'GROQ_API_KEY':'','TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':''});self.env.start()
  ingest([row(1,'Nike Black Running Shoes Size UK 9','Fashion & Accessories','Nike',1200,{'colour':'Black','size':'9'},4.1),row(2,'Puma Blue Running Shoes Size UK 8','Fashion & Accessories','Puma',900,{'colour':'Blue','size':'8'}),row(3,'Apple iPhone 15','Smartphones','Apple',40000),row(4,'Example Case Cover for iPhone 15','Smartphones','Example',500),row(5,'Apple iPhone 15 Pro','Smartphones','Apple',55000),row(6,'Example Case Cover for iPhone 15 Pro','Smartphones','Example',700)])
  self.client=TestClient(app,headers={'X-ShopSmart-Guest':'a'*64});self.client.__enter__();self.rate=patch('backend.main.guest_limit');self.rate.start()
 def tearDown(self):
  self.rate.stop();self.client.__exit__(None,None,None);self.env.stop();self.tmp.cleanup()
 def imp(self,**kw):return evidence.import_manifest(evidence.Manifest.model_validate(kw),self.root)
 def image(self,n,colour,file):
  (self.root/file).write_bytes(png(colour));return {**source(n),'file':file}
 def search(self,colour,criteria=None):
  r=self.client.post('/api/v3/image-search',json={'mime':'image/png','image_base64':base64.b64encode(png(colour)).decode(),'criteria':criteria or {}});self.assertEqual(r.status_code,200,r.text);return r.json()
 def get(self,path):return self.client.get(path).json()
 def test_image_import_index_carousel_and_budget(self):
  im=self.image(1,'red','a.png');blue=self.image(2,'blue','b.png')
  alternative=self.image(1,'red','c.png') # same bytes -> deduplicated
  alt2=self.image(1,'orange','d.png')
  counts=self.imp(images=[im,blue,alternative,alt2]);self.assertEqual(counts['images'],3)
  self.assertEqual(self.imp(images=[im])['images'],3)
  p=master.get_product(pid(1));self.assertEqual(len(p['images']),2)
  for url in p['images']:
   r=self.client.get(url);self.assertEqual(r.status_code,200);self.assertEqual(r.headers['content-type'],'image/jpeg');Image.open(io.BytesIO(r.content)).verify()
  self.assertEqual(len(master.paginated({'category':'Footwear'},1,20)[0][1]['images']),2)
  matches=self.search('red')['products'];self.assertEqual(matches[0]['id'],pid(1));self.assertEqual(matches[0]['visual_similarity'],1)
  self.assertTrue(all(p['price']<=1000 for p in self.search('red',{'max_price':1000})['products']))
  self.assertFalse(self.search('red',{'max_price':1})['products'])
  self.assertEqual(self.get('/api/v3/capabilities')['evidence_counts']['images'],3)
  self.assertEqual(self.client.get('/api/v3/images/'+'0'*64).status_code,404)
 def test_source_link_carousel_without_indexing(self):
  self.imp(image_links=[{**source(1),'image_url':'https://example.test/product-photo.png'}])
  self.assertEqual(master.get_product(pid(1))['images'],['https://example.test/product-photo.png'])
  self.assertEqual(self.get('/api/v3/capabilities')['image_carousel'],'available')
  self.assertEqual(self.search('red')['status'],'blocked')
  with self.assertRaises(ValueError):self.imp(image_links=[{**source(1),'image_url':'http://example.test/invalid.png'}])
 def test_unknown_images_and_invalid_file(self):
  self.assertEqual(self.search('red')['status'],'blocked')
  (self.root/'fake.png').write_bytes(b'not an image')
  with self.assertRaises(ValueError):self.imp(images=[{**source(1),'file':'fake.png'}])
  with self.assertRaises(ValueError):self.imp(images=[{**source(1),'file':'../escape.png'}])
  with self.assertRaises(ValueError):self.imp(images=[{**source(1),'file':'/etc/passwd'}])
  self.assertEqual(evidence.counts()['images'],0)
  r=self.client.post('/api/v3/image-search',json={'mime':'image/jpeg','image_base64':base64.b64encode(png('blue')).decode()});self.assertEqual(r.status_code,422)
 def test_review_source_and_idempotency(self):
  reviews=[{**source(1),'review_text':'The shoe is comfortable and the fit is good.'},{**source(1),'review_text':'The fit is tight and the material feels rough.'}]
  self.imp(reviews=reviews+[reviews[0]]);self.imp(reviews=reviews)
  d=self.get('/api/v3/products/'+pid(1)+'/reviews')
  self.assertEqual(d['imported_review_count'],2);self.assertEqual(d['summary'][0]['theme'],'fit');self.assertTrue(d['summary'][0]['recurring']);self.assertIsNone(d['review_count'])
  self.assertEqual(d['summary'][0]['examples'][0]['source_url'],source(1)['source_url'])
  self.assertEqual(self.get('/api/v3/products/'+pid(2)+'/reviews')['status'],'blocked')
 def test_v34_negated_praise_not_positive(self):
  self.imp(reviews=[{**source(1),'review_text':'This is not excellent. I was disappointed.'},{**source(1),'review_text':'Excellent comfort.'}])
  d=self.get('/api/v3/products/'+pid(1)+'/reviews')
  self.assertEqual(d['statements']['praise_cues']['mentions'],1)
  self.assertEqual(d['statements']['complaint_cues']['mentions'],1)
 def test_aggregate_reviews_not_counted_as_individual(self):
  self.imp(review_bundles=[{**source(1),'review_text':'Fixture: the battery was good, but the screen was slow.','reported_ids':8}])
  d=self.get('/api/v3/products/'+pid(1)+'/reviews')
  self.assertEqual(d['status'],'available')
  self.assertEqual(d['imported_review_count'],0)
  self.assertEqual(d['aggregate_review_evidence']['source_bundle_count'],1)
  self.assertTrue(d['aggregate_review_evidence']['themes'])
  self.assertEqual(d['summary'],[])
  self.assertEqual(self.get('/api/v3/capabilities')['evidence_counts']['review_bundles'],1)
 def test_atomic_unknown_product_and_malformed_url(self):
  with self.assertRaises(ValueError):self.imp(reviews=[{**source(1),'review_text':'fixture'},{**source(999),'review_text':'fixture'}])
  self.assertEqual(evidence.counts()['reviews'],0)
  with self.assertRaises(ValueError):self.imp(reviews=[{**source(1),'source_url':'javascript:alert(1)','review_text':'fixture'}])
 def test_compatibility_exact_claim_and_unknown(self):
  f=lambda a,b:self.client.post('/api/v3/compatibility',json={'ids':[pid(a),pid(b)]}).json()
  self.assertEqual(f(3,4)['status'],'catalog_claim')
  self.assertEqual(f(3,6)['status'],'unknown')
  self.assertEqual(f(5,6)['status'],'catalog_claim')
  self.assertEqual(f(1,2)['status'],'unknown')
  self.imp(compatibility=[{**source(3),'accessory_id':pid(4),'status':'incompatible','evidence':'TEST ONLY: source states incompatible'}])
  self.assertEqual(f(4,3)['status'],'incompatible');self.assertEqual(f(3,4)['source_url'],source(3)['source_url'])
 def test_size_assistance(self):
  self.assertEqual(self.get('/api/v3/products/'+pid(1)+'/size')['status'],'unknown')
  chart={**source(1),'measurement_type':'foot','unit':'cm','size_system':'UK','rows':[{'size':'8','ranges':{'foot_length':[25.0,26.0]}},{'size':'9','ranges':{'foot_length':[26.0,27.0]}}]}
  self.imp(size_charts=[chart])
  url='/api/v3/products/'+pid(1)+'/size';self.assertEqual(self.get(url)['required_measurements'],['foot_length'])
  self.assertEqual(self.client.post(url,json={'measurements':{'foot_length':26.3}}).json()['matching_chart_sizes'],['9'])
  self.assertEqual(self.client.post(url,json={'measurements':{'foot_length':26}}).json()['matching_chart_sizes'],['8','9'])
  self.assertEqual(self.client.post(url,json={'measurements':{'foot_length':30}}).json()['status'],'no_match')
  self.assertEqual(self.client.post(url,json={'measurements':{'foot_length':0}}).status_code,422)
  self.assertEqual(self.client.post(url,json={'measurements':{'chest':100}}).json()['status'],'measurements_required')
  self.assertEqual(self.get('/api/v3/products/'+pid(2)+'/size')['status'],'unknown')
  chart['rows'][0]['ranges']['foot_length']=[27,25]
  with self.assertRaises(ValueError):self.imp(size_charts=[chart])
 def test_evidence_retained_after_product_refresh(self):
  self.imp(images=[self.image(1,'red','a.png')],reviews=[{**source(1),'review_text':'Test review'}])
  # Refresh the archived existing ID through the production classification upsert.
  with master.transaction() as c:master._upsert(c,[row(1,'Nike Black Running Shoes Size UK 9','Fashion & Accessories','Nike',1200,{'colour':'Black','size':'9'},4.1)],[])
  self.assertTrue(master.get_product(pid(1))['images'])
  self.assertEqual(evidence.counts()['reviews'],1)
 def test_multilingual_native_numerals_and_context(self):
  for msg,lang,follow in [('काले रनिंग जूते २००० रुपये से कम साइज़ ९','hi','१५००'),('నలుపు రన్నింగ్ షూస్ ౨౦౦౦ లోపు సైజు ౯','te','౧౫౦౦'),('mujhe kala running joote 2000 ke andar size 9','hinglish','1500')]:
   d=self.client.post('/api/chat',json={'message':msg}).json()
   self.assertEqual(d['language'],lang);self.assertEqual([p['id'] for p in d['products']],[pid(1)])
   d=self.client.post('/api/chat',json={'message':'Apply budget','session_id':d['session_id'],'action':{'type':'budget','min_price':0,'max_price':1500}}).json()
   self.assertEqual(d['language'],lang)
 def test_generic_brand_is_not_product_type_filter(self):
  # A genuine catalog brand label matching a query adjective is ambiguous.
  with master.transaction() as c:
   master.q(c,'UPDATE brands SET name=? WHERE id=?',('Running','nike'))
  master.clear_cache()
  d=self.client.post('/api/chat',json={'message':'running shoes under ₹2000'}).json()
  self.assertEqual(len(d['products']),2)
  self.assertFalse(d['preferences']['criteria'].get('brand'))
  d=self.client.post('/api/chat',json={'message':'running shoes brand Running under ₹2000'}).json()
  self.assertEqual(d['preferences']['criteria']['brand'],'Running')
 def test_gift_preferences_not_lost(self):
  d=self.client.post('/api/chat',json={'message':'Gift for my mother birthday black running shoes size 9'}).json()
  self.assertEqual(d['gift_missing'],['budget'])
  d=self.client.post('/api/chat',json={'message':'2000','session_id':d['session_id']}).json()
  self.assertEqual([x['id'] for x in d['products']],[pid(1)])
  self.assertEqual(d['preferences']['recipient'],'mother')
  self.assertEqual(d['preferences']['criteria']['attributes']['size'],'9')
 def test_verified_cloud_auth_and_isolation(self):
  # Real EdDSA signatures, verification and API/DB; only JWKS HTTP transport mocked.
  key=Ed25519PrivateKey.generate();pub=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
  issuer='https://auth.example.test';kid='fixture-'+str(time.time())
  jwks={'keys':[{'kty':'OKP','crv':'Ed25519','x':base64.urlsafe_b64encode(pub).decode().rstrip('='),'kid':kid,'alg':'EdDSA'}]}
  res=Mock();res.json.return_value=jwks
  def token(subject,verified=True):
   now=int(time.time());return 'Bearer '+jwt.encode({'sub':subject,'iss':issuer,'aud':issuer,'exp':now+600,'iat':now,'emailVerified':verified},key,algorithm='EdDSA',headers={'kid':kid})
  with patch.dict(os.environ,{'NEON_AUTH_BASE_URL':issuer,'NEON_AUTH_JWKS_URL':issuer+'/jwks'}),patch('backend.auth.httpx.get',return_value=res):
   a={'Authorization':token('fixture-a')};b={'Authorization':token('fixture-b')}
   self.assertEqual(self.client.get('/api/workspace').status_code,401)
   self.assertEqual(self.client.get('/api/workspace',headers={'Authorization':token('fixture-unverified',False)}).status_code,403)
   self.assertEqual(self.client.get('/api/workspace',headers={'Authorization':'Bearer broken'}).status_code,401)
   a['X-ShopSmart-Workspace-Epoch']=self.client.get('/api/workspace',headers=a).json()['epoch']
   b['X-ShopSmart-Workspace-Epoch']=self.client.get('/api/workspace',headers=b).json()['epoch']
   payload={'profile':{'budget':1500,'brand':'Nike'},'saved':[{'id':pid(1)}],'recent':[{'id':pid(2)}],'sessions':[]}
   self.assertEqual(self.client.put('/api/workspace',headers=a,json=payload).status_code,200)
   self.assertEqual(self.client.get('/api/workspace',headers=a).json()['data'],payload)
   self.assertEqual(self.client.get('/api/workspace',headers=b).json()['data']['saved'],[])
   d=self.client.post('/api/chat',headers=a,json={'message':'shoes under 2000'}).json()
   self.assertEqual(self.client.post('/api/chat',headers=b,json={'message':'show more','session_id':d['session_id']}).status_code,403)
   self.assertEqual(self.client.put('/api/workspace',headers=a,json={}).status_code,200)
   self.assertEqual(self.client.get('/api/workspace',headers=a).json()['data']['profile'],{})
   self.assertEqual(self.client.put('/api/workspace',headers=b,json=payload).status_code,200)
   self.assertEqual(self.client.post('/api/workspace/erase',headers=a,json={'confirmation':'wrong'}).status_code,422)
   self.assertEqual(self.client.post('/api/chat',headers={'Authorization':a['Authorization']},json={'message':'shoes under 2000'}).status_code,428)
   erased=self.client.post('/api/workspace/erase',headers=a,json={'confirmation':'ERASE_SHOPPING_DATA'})
   self.assertEqual(erased.status_code,200)
   next_epoch=erased.json()['epoch'];self.assertNotEqual(next_epoch,a['X-ShopSmart-Workspace-Epoch'])
   self.assertEqual(self.client.put('/api/workspace',headers=a,json=payload).status_code,409)
   self.assertEqual(self.client.post('/api/chat',headers=a,json={'message':'shoes under 2000'}).status_code,409)
   self.assertEqual(self.client.post('/api/workspace/erase',headers=a,json={'confirmation':'ERASE_SHOPPING_DATA'}).status_code,409)
   # The stream has a status event followed by a structured stale-generation error.
   events=self.client.post('/api/chat/stream',headers=a,json={'message':'shoes under 2000'}).text.splitlines()
   self.assertEqual(__import__('json').loads(events[-1])['status'],409)
   a['X-ShopSmart-Workspace-Epoch']=next_epoch
   self.assertEqual(self.client.post('/api/chat',headers=a,json={'message':'show more','session_id':d['session_id']}).status_code,404)
   self.assertEqual(self.client.post('/api/chat',headers=a,json={'message':'shoes under 2000'}).status_code,200)

   self.assertIsNone(master.session_get(d['session_id'],'fixture-a'))
   self.assertEqual(self.client.get('/api/workspace',headers=a).json()['data']['saved'],[])
   self.assertEqual(self.client.get('/api/workspace',headers=b).json()['data'],payload)
