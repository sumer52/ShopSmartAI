"""Isolated tests of V3.2 source policies, privacy, quota and semantic filtering."""
import base64,importlib.util,io,json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
import jwt
from PIL import Image
from fastapi.testclient import TestClient
from backend import auth,evidence,master,semantic
from backend.catalog import ingest,transaction
from backend.memory import quota,web_quota,save_workspace,workspace,erase_workspace
from backend.main import app
from test_v3 import row

class V32Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':str(self.root/'test.sqlite'),'GROQ_API_KEY':'','TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':'','SHOPSMART_LOCAL_RESEARCH_EVIDENCE':'false','SHOPSMART_SEMANTIC_INDEX':''});self.env.start()
  rows=[row(1,'Nike Black Running Shoes Size UK 9','Fashion & Accessories','Nike',1200,{'colour':'Black','size':'9'},4.1),row(2,'Puma Blue Running Shoes Size UK 8','Fashion & Accessories','Puma',900,{'colour':'Blue','size':'8'},4.8),row(3,'Puma Black Running Shoes Size UK 9','Fashion & Accessories','Puma',1700,{'colour':'Black','size':'9'},4.2),row(4,'Puma Red Running Shoes Size UK 10','Fashion & Accessories','Puma',2100,{'colour':'Red','size':'10'},4.7),row(5,'Samsung Smart TV LED','Televisions','Samsung',15000),row(6,'Nike Red Running Shoes Size UK 8','Fashion & Accessories','Nike',1100,{'colour':'Red','size':'8'},4.9)]
  for p in rows:p['source']='https://www.kaggle.com/datasets/shivamb/fashion-clothing-products-catalog' if p['category']=='Fashion & Accessories' else 'https://www.kaggle.com/datasets/prothomeshmistry/amazon-electronics-and-accessories-2025'
  rows[0]['images']=['https://example.test/unverified-raw.jpg']
  ingest(rows)
  self.client=TestClient(app,headers={'X-ShopSmart-Guest':'a'*64});self.client.__enter__();self.limit=patch('backend.main.guest_limit');self.limit.start()
 def tearDown(self):
  self.limit.stop();self.client.__exit__(None,None,None);self.env.stop();self.tmp.cleanup();master.clear_cache()
 def pid(self,i):return f'{i:024x}'
 def source(self,i,license):return {'product_id':self.pid(i),'source_url':'https://example.test/fixture','author':'Synthetic test','license':license}
 def test_restricted_source_gate(self):
  src=self.source(1,'CC BY-NC-SA 4.0 (non-commercial staging only)')
  f=self.root/'photo.png';Image.new('RGB',(8,8),'red').save(f)
  manifest=evidence.Manifest.model_validate({'images':[{**src,'file':f.name}],'image_links':[{**src,'image_url':'https://example.test/blocked.png'}],'review_bundles':[{**src,'review_text':'Test fixture comfortable fit','reported_ids':3}],'size_charts':[{**src,'size_system':'UK','measurement_type':'foot','unit':'cm','rows':[{'size':'9','ranges':{'foot_length':[26,27]}}]}],'compatibility':[{**src,'accessory_id':self.pid(2),'status':'compatible','evidence':'Synthetic fixture'}]})
  evidence.import_manifest(manifest,self.root)
  with transaction() as c:image_id=c.execute('SELECT id FROM evidence_images').fetchone()[0]
  self.assertEqual(evidence.counts()['review_bundles'],0)
  self.assertEqual(evidence.reviews(self.pid(1))['status'],'blocked')
  self.assertEqual(master.get_product(self.pid(1))['images'],[])
  self.assertEqual(self.client.get('/api/v3/images/'+image_id).status_code,404)
  self.assertEqual(evidence.size_assistance(self.pid(1))['status'],'unknown')
  self.assertEqual(evidence.compatibility(self.pid(1),self.pid(2))['status'],'unknown')
  with patch.dict(os.environ,{'SHOPSMART_LOCAL_RESEARCH_EVIDENCE':'true'}):
   self.assertEqual(evidence.counts()['review_bundles'],1)
   self.assertEqual(evidence.reviews(self.pid(1))['aggregate_review_evidence']['source_bundle_count'],1)
   self.assertEqual(len(master.get_product(self.pid(1))['images']),2)
   self.assertEqual(self.client.get('/api/v3/images/'+image_id).status_code,200)
   with patch.dict(os.environ,{'DATABASE_URL':'postgresql://not-connected/disposable'}):
    from backend.evidence_policy import access
    self.assertFalse(access(src['license']))
 def test_unrecognized_rights_not_rendered(self):
  evidence.import_manifest(evidence.Manifest.model_validate({'reviews':[{**self.source(1,'Unknown license'),'review_text':'Fixture only'}], 'image_links':[{**self.source(1,'All rights reserved'),'image_url':'https://example.test/unverified.png'}]}),self.root)
  self.assertEqual(evidence.reviews(self.pid(1))['status'],'blocked')
  self.assertEqual(master.get_product(self.pid(1))['images'],[])
 def test_related_negative_constraints(self):
  req={'product_id':self.pid(1),'criteria':{'max_price':2000,'min_rating':4.5,'exclude_attributes':{'colour':['Red']},'exclude_brands':['Nike']},'kind':'similar'}
  r=self.client.post('/api/v3/related',json=req)
  self.assertEqual(r.status_code,200,r.text);self.assertEqual([p['id'] for p in r.json()['products']],[self.pid(2)])
  req['criteria']['category']='Televisions'
  self.assertEqual(self.client.post('/api/v3/related',json=req).json()['products'],[])
 def test_session_deleted_cannot_be_recreated_by_existing_update(self):
  sid=master.session_save(None,'alice',{'criteria':{'category':'Footwear'}})
  with self.assertRaises(PermissionError):master.session_save(sid,'bob',{})
  with self.assertRaises(PermissionError):master.session_delete(sid,'bob')
  self.assertTrue(master.session_delete(sid,'alice'))
  with self.assertRaises(PermissionError):master.session_save(sid,'alice',{})
  self.assertIsNone(master.session_get(sid,'alice'))
 def test_erase_owner_data_not_other_user(self):
  a=master.session_save(None,'alice',{},[self.pid(1)],[self.pid(1),self.pid(2)])
  b=master.session_save(None,'bob',{},[self.pid(2)])
  for user in ['alice','bob']:save_workspace(user,{'sessions':[{'title':user}],'profile':{}})
  with transaction() as c:
   c.execute('INSERT INTO user_preferences VALUES (?,?,?)',('alice','{}',master.now()))
   c.execute('INSERT INTO product_bundles VALUES (?,?,?,?,?,?)',('bundle-a',a,'[]',1,'INR',master.now()))
  self.assertEqual(erase_workspace('alice')['sessions_deleted'],1)
  self.assertIsNone(master.session_get(a,'alice'));self.assertIsNotNone(master.session_get(b,'bob'))
  self.assertEqual(workspace('alice')['data']['sessions'],[]);self.assertEqual(workspace('bob')['data']['sessions'][0]['title'],'bob')
  with transaction() as c:
   for table in ('recommendation_history','comparison_history','product_bundles'):self.assertEqual(c.execute(f'SELECT COUNT(*) FROM {table} WHERE session_id=?',(a,)).fetchone()[0],0)
   self.assertEqual(c.execute("SELECT COUNT(*) FROM user_preferences WHERE owner_id='alice'").fetchone()[0],0)
  self.assertEqual(self.client.post('/api/workspace/erase',json={'confirmation':'ERASE_SHOPPING_DATA'}).status_code,401)
 def test_quota_denial_rolls_back_all_reservations(self):
  with patch.dict(os.environ,{'AI_GLOBAL_DAILY_LIMIT':'1','AI_DAILY_LIMIT':'1','WEB_DAILY_LIMIT':'1','WEB_MONTHLY_LIMIT':'5'}):
   self.assertTrue(quota('alice'));self.assertFalse(quota('bob'))
   self.assertTrue(web_quota('alice'));self.assertFalse(web_quota('bob'))
   with transaction() as c:
    self.assertEqual(c.execute("SELECT requests FROM ai_daily_usage WHERE user_id='quota:global'").fetchone()[0],1)
    self.assertIsNone(c.execute("SELECT requests FROM ai_daily_usage WHERE user_id='quota:user:bob'").fetchone())
    self.assertEqual(c.execute("SELECT requests FROM ai_daily_usage WHERE user_id='web:global:monthly'").fetchone()[0],1)
 def test_auth_cache_is_scoped_and_unknown_kids_throttled(self):
  key=Ed25519PrivateKey.generate();p=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
  res=Mock();res.json.return_value={'keys':[{'kty':'OKP','crv':'Ed25519','x':base64.urlsafe_b64encode(p).decode().rstrip('='),'kid':'v32','alg':'EdDSA'}]}
  def token(origin,kid='v32'):
   now=int(time.time());return jwt.encode({'sub':'alice','iss':origin,'aud':origin,'iat':now,'exp':now+60,'emailVerified':True},key,algorithm='EdDSA',headers={'kid':kid})
  origin='https://v32.example.test'
  with patch.dict(os.environ,{'NEON_AUTH_BASE_URL':origin,'NEON_AUTH_JWKS_URL':origin+'/jwks'}),patch('backend.auth.httpx.get',return_value=res) as get:
   self.assertEqual(auth.verify(token(origin)),'alice')
   for i in range(6):
    with self.assertRaises(Exception):auth.verify(token(origin,'unknown'+str(i)))
   self.assertEqual(get.call_count,1)
   with patch.dict(os.environ,{'NEON_AUTH_BASE_URL':'https://different.example.test','NEON_AUTH_JWKS_URL':'https://different.example.test/jwks'}):
    res.json.return_value={'keys':[]}
    with self.assertRaises(Exception):auth.verify(token('https://different.example.test'))
    self.assertEqual(get.call_count,2)
 def test_ambiguous_ram_and_impossible_screen_suppressed(self):
  from backend.taxonomy import extract,quality_flags
  p={'name':'Notebook 500GB/ Linux', 'category':'Laptops','specs':{'ram_gb':'8','screen_size_inches':'0.5','refresh_rate_hz':'10'}}
  self.assertIn('Title RAM conflicts with source RAM',quality_flags(p))
  values=extract(p,'Laptops','Laptop')
  self.assertNotIn('ram_gb',values);self.assertNotIn('screen_inches',values);self.assertNotIn('refresh_rate_hz',values)
 def test_semantic_disabled_and_strict_numerics(self):
  r=self.client.post('/api/v3/semantic-search',json={'query':'running shoes','criteria':{'category':'Footwear'}})
  self.assertEqual(r.json()['status'],'blocked')
  self.assertEqual(self.client.post('/api/v3/semantic-search',json={'query':'iPhone 13','criteria':{'category':'Smartphones'}}).status_code,422)
  self.assertEqual(self.client.post('/api/v3/semantic-search',json={'query':'running shoes'}).status_code,422)
 @unittest.skipUnless(importlib.util.find_spec('numpy') and importlib.util.find_spec('sklearn'),
  'optional semantic deps (requirements-semantic.txt) not installed')
 def test_semantic_index_actual_training_on_isolated_fixtures(self):
  from scripts.build_semantic_index import build
  path=self.root/'index.npz';meta=build(path,4);self.assertEqual(meta['products'],6)
  with patch.dict(os.environ,{'SHOPSMART_SEMANTIC_INDEX':str(path)}):
   r=self.client.post('/api/v3/semantic-search',json={'query':'running shoes','criteria':{'category':'Footwear','max_price':1300,'exclude_brands':['Nike'],'exclude_attributes':{'colour':['Red']}}})
   self.assertEqual(r.status_code,200,r.text)
   self.assertEqual([p['id'] for p in r.json()['items']],[self.pid(2)])
   self.assertEqual(self.client.post('/api/v3/semantic-search',json={'query':'running shoes','criteria':{'category':'Footwear','max_price':1}}).json()['items'],[])
