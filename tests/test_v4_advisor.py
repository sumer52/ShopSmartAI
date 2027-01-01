import os,tempfile,unittest
from unittest.mock import patch
from datetime import datetime,timezone
from fastapi.testclient import TestClient
from backend.catalog import ingest
from backend import master,advisor,review_intelligence,purchase,retailer
from backend.main import app

class V4Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory()
  cls.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':cls.tmp.name+'/db.sqlite','GROQ_API_KEY':'','TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':''});cls.env.start()
  def p(i,name,brand,price,specs,link=''):
   return dict(id=f'{i:024x}',name=name,category='Smartphones',brand=brand,price=price,currency='INR',specs=specs,source='https://www.kaggle.com/datasets/example/v4-fixture',license='CC0',snapshot='2025',product_url=link,rating=None)
  ingest([p(1,'Samsung Galaxy A14 5G Smartphone 8 GB RAM','Samsung',18000,{'network':'5G','ram_gb':'8','battery_mah':'5000'},'https://www.flipkart.com/test-phone/p/itmabc123'),p(2,'Samsung Galaxy A13 4G Smartphone','Samsung',13000,{'network':'4G','ram_gb':'4'}),p(3,'Motorola Test 5G Smartphone','Motorola',19000,{'network':'5G','ram_gb':'8'},'https://evil.example/p/test'),p(4,'Samsung Galaxy A34 5G Smartphone','Samsung',24000,{'network':'5G','ram_gb':'12'})])
  cls.client=TestClient(app,headers={'X-ShopSmart-Guest':'a'*64});cls.client.__enter__();cls.limiter=patch('backend.main.guest_limit');cls.limiter.start()
 @classmethod
 def tearDownClass(cls):cls.limiter.stop();cls.client.__exit__(None,None,None);cls.env.stop();cls.tmp.cleanup()
 def chat(self,message,**kwargs):
  r=self.client.post('/api/chat',json={'message':message,**kwargs});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_150_natural_language_cases(self):
  # 27 distinct topics × 6 ordinary phrasings: real routed HTTP conversations,
  # no model credentials and no product retrieval for knowledge turns.
  forms=['What is {}?','Define {}.','Explain {}.','Meaning of {}','Tell me about {}','What does {} mean?']
  cases=[(f.format(term),term) for term in advisor.KNOWLEDGE for f in forms]
  self.assertGreaterEqual(len(cases),150)
  with patch('backend.master.recommend',side_effect=AssertionError('Knowledge must not rank inventory')):
   for message,term in cases:
    with self.subTest(message=message):
     d=self.chat(message);self.assertEqual(d['intent'],'shopping_knowledge');self.assertEqual(d['text'],advisor.KNOWLEDGE[term]);self.assertEqual(d['products'],[]);self.assertEqual(d['mode'],'conversation')
 def test_greetings_and_memory(self):
  d=self.chat('I need a phone');sid=d['session_id']
  d=self.chat('₹20,000',session_id=sid);self.assertEqual(d['preferences']['budget'],20000)
  d=self.chat('Hi',session_id=sid);self.assertEqual(d['text'],'Hey! 👋');self.assertEqual(d['preferences']['budget'],20000);self.assertFalse(d['products'])
  d=self.chat('Gaming',session_id=sid);self.assertEqual(d['preferences']['use_case'],'gaming')
  d=self.chat('Samsung only',session_id=sid);self.assertTrue(d['products']);self.assertTrue(all(x['brand']=='Samsung' and x['price']<=20000 for x in d['products']))
  d=self.chat('Increase my budget by ₹5,000',session_id=sid);self.assertEqual(d['preferences']['budget'],25000)
  d=self.chat('Forget Samsung',session_id=sid);self.assertFalse(d['preferences']['criteria'].get('brand'));self.assertEqual(d['preferences']['budget'],25000);self.assertEqual(d['preferences']['use_case'],'gaming')
 def test_compare_first_two_natural_reference(self):
  d=self.chat('5G phones under ₹25,000');sid=d['session_id']
  self.assertGreaterEqual(len(d['products']),2)
  expected=[p['id'] for p in d['products'][:2]]
  d=self.chat('Compare the first two',session_id=sid)
  self.assertEqual([p['id'] for p in d['comparison']['products']],expected)
 def test_strict_network_budget(self):
  d=self.chat('Samsung 5G phone under ₹20,000');self.assertTrue(d['products']);self.assertEqual([x['id'] for x in d['products']],[f'{1:024x}'])
  self.assertEqual(d['preferences']['criteria']['attributes']['network'],'5G')
 def test_inventory_review_purchase_session(self):
  d=self.chat('What categories are available?');self.assertIn('Smartphones',d['text']);self.assertFalse(d['products'])
  d=self.chat('Samsung 5G phones under ₹20,000');sid=d['session_id']
  r=self.chat('Are the reviews reliable?',session_id=sid);self.assertEqual(r['review_insights']['status'],'blocked');self.assertEqual(r['review_insights']['intelligence']['analyzed_reviews'],0)
  r=self.chat('I want to buy the first phone',session_id=sid);self.assertEqual(r['purchase']['status'],'selected');self.assertIsNone(r['purchase']['url'])
  r=self.chat('Confirm selection',session_id=sid);self.assertEqual(r['purchase']['status'],'confirmed');self.assertEqual(r['purchase']['retailer'],'Flipkart');self.assertIn('Historical',r['purchase']['note'])
  response=self.client.post('/api/chat',json={'message':'Confirm selection','session_id':sid},headers={'X-ShopSmart-Guest':'b'*64});self.assertEqual(response.status_code,403)
  r=self.chat('Select test',action={'type':'purchase_select','product_id':f'{3:024x}'});self.assertEqual(r['purchase']['status'],'link_unavailable')
 def test_multilingual_and_validated_llm(self):
  for q,lang in [('RAM क्या है','hi'),('RAM kya hai','hinglish'),('RAM అంటే ఏమిటి','te')]:
   d=self.chat(q,language=lang);self.assertEqual(d['intent'],'shopping_knowledge');self.assertFalse(d['products']);self.assertEqual(d['language'],lang)
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'general_knowledge','answer':'A warranty covers specific defects.'}):self.assertEqual(advisor.general_decision('How does coverage work','en')[0],'general_knowledge')
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'general_knowledge','answer':'http://evil.example'}):self.assertIsNone(advisor.general_decision('How does coverage work','en'))
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'catalog','answer':'','product_ids':['fictional']}):self.assertIsNone(advisor.general_decision('What should I know','en'))
 def test_review_flags_and_url_safety(self):
  rows=[('1','Battery is excellent. Delivery was poor.','https://example.com'),('2','Buy now best ever discount code','https://example.com'),('3','Buy now best ever discount code','https://example.com'),('4','Good','https://example.com')]
  d=review_intelligence.analyze(rows);self.assertEqual(d['analyzed_reviews'],4);self.assertEqual(d['credibility_counts']['potentially suspicious'],2);self.assertEqual(d['credibility_counts']['insufficient evidence'],1);self.assertEqual(d['suspicious_patterns']['duplicate text'],2)
  self.assertIn('delivery/seller',[a['aspect'] for a in d['aspects']])
  for u in ['http://www.flipkart.com/x/p/itmabc123','https://www.flipkart.com.evil.com/x/p/itmabc123','https://www.flipkart.com@evil.com/x/p/itmabc123','https://www.flipkart.com/x/p/itmabc123?redirect=https://evil.com','https://www.flipkart.com/search?q=phone']:self.assertIsNone(purchase.retailer_link(u))
 def test_provider_offline_authorization_and_idempotency(self):
  retailer.init_storage()
  offer={'retailer':'Flipkart','external_id':'fixture','title':'Fixture phone','category':'Smartphones','price':12000,'product_url':'https://www.flipkart.com/fixture/p/itmabc123','observed_at':datetime.now(timezone.utc).isoformat(),'authorization_ref':'TEST FIXTURE ONLY'}
  with self.assertRaises(PermissionError):retailer.ingest([offer])
  self.assertEqual(retailer.ingest([offer,offer],authorization_confirmed=True)['accepted'],1)
  self.assertEqual(retailer.ingest([offer],authorization_confirmed=True)['accepted'],1)
  with master.transaction() as c:
   self.assertEqual(master.q(c,'SELECT COUNT(*) FROM retailer_offers_v4').fetchone()[0],1)
   self.assertEqual(master.q(c,'SELECT COUNT(*) FROM retailer_prices_v4').fetchone()[0],1)
