import os,tempfile,unittest
from unittest.mock import patch
from backend.catalog import ingest
from backend.assistant import chat
from backend.retrieval import is_catalog_item
from backend.research import scrub_query
from backend.memory import init_memory,web_quota,quota
def product(id,name,category,price,specs=None):
 return dict(id=f'{id:024x}',name=name,category=category,brand=name.split()[0],price=price,currency='INR',specs=specs or {},source='https://www.kaggle.com/datasets/example',license='CC0',snapshot='2025',product_url='',rating=None)
class RAGTests(unittest.TestCase):
 def setUp(self):
  self.dir=tempfile.TemporaryDirectory()
  self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':self.dir.name+'/t.sqlite','GROQ_API_KEY':'','TAVILY_API_KEY':''})
  self.env.start()
  self.laptop=product(1,'TestBook 16 Laptop','Laptops',49000,{'ram_gb':'16','storage_gb':'512','cpu_name':'Intel Core i5','weight_kg':'1.5'})
  self.phone=product(2,'Apple iPhone 13','Smartphones',45000,{'ram':'4 GB RAM, 128 GB inbuilt','battery':'3200 mAh','sim':'5G'})
  self.case=product(3,'Waterproof phone pouch case for Apple iPhone 17 Pro Max','Smartphones',999)
  self.second=product(4,'TestBook 8 Laptop','Laptops',35000,{'ram_gb':'8','storage_gb':'256','cpu_name':'Intel Core i3'})
  ingest([self.laptop,self.phone,self.case,self.second]);init_memory()
 def tearDown(self):
  self.env.stop();self.dir.cleanup()
 def test_greeting_general_and_thanks(self):
  for q in ('Hello','Thanks','How are you?','What is RAM?'):
   d=chat(q,{});self.assertEqual(d['mode'],'conversation');self.assertFalse(d['products'])
  self.assertIn('short-term',chat('What is RAM?',{})['text'])
 def test_general_llm_route(self):
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'general','answer':'Hello! How can I help you today?'}):
   d=chat('I am having a nice day',{});self.assertEqual(d['mode'],'conversation');self.assertIn('help you',d['text'])
 def test_catalog_browse(self):
  d=chat('What laptops do you have?',{});self.assertEqual(d['mode'],'catalog');self.assertEqual(len(d['products']),2)
  self.assertTrue(all(p['category']=='Laptops' for p in d['products']))
 def test_budget_and_rag_grounded(self):
  d=chat('Need laptop under ₹50000 for coding with 16 GB RAM',{})
  self.assertEqual([p['id'] for p in d['products']],[self.laptop['id']]);self.assertIn(self.laptop['name'],d['text'])
  self.assertNotIn(self.second['name'],d['text'])
 def test_misrouted_model_does_not_break_followup(self):
  prior={'category':'Laptops','budget':50000,'budget_answered':True}
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'followup','category':'Laptops','answer':None}):
   d=chat('Coding and college',prior)
   self.assertEqual(d['mode'],'catalog');self.assertGreater(len(d['products']),0)
 def test_postgres_bind_markers(self):
  from backend.catalog import adapt
  from backend.retrieval import numeric
  with patch.dict(os.environ,{'DATABASE_URL':'postgresql://test'}):
   sql="SELECT "+numeric('ram_gb')+" FROM products WHERE category=? AND price<=?"
   self.assertEqual(adapt(sql).count('%s'),2)
   self.assertIn("'a?b'",adapt("SELECT 'a?b' WHERE id=?"))
 def test_exact_names_no_accessory(self):
  d=chat('iPhone 17 Pro Max',{});self.assertFalse(d['products']);self.assertIn('exact documented match',d['text'])
  d=chat('iPhone 13',{});self.assertEqual([p['id'] for p in d['products']],[self.phone['id']])
  self.assertFalse(is_catalog_item(self.case,'iPhone 17 Pro Max'))
 def test_no_fake_model_from_ai(self):
  with patch('backend.llm.AssistantModel.json',return_value={'focus_id':'does-not-exist','evidence_keys':['fictional_spec']}):
   d=chat('Laptop under ₹60000 for coding',{})
   self.assertIn(self.laptop['name'],d['text']);self.assertNotIn('does-not-exist',d['text']);self.assertNotIn('fictional_spec',d['text'])
 def test_followup_comparison(self):
  d=chat('Compare these',{'category':'Laptops'},recent_ids=[self.laptop['id'],self.second['id']])
  self.assertEqual(len(d['comparison']['products']),2);self.assertIn('Recorded price',[r['label'] for r in d['comparison']['rows']])
  d=chat('Tell me more about the second one',{'category':'Laptops'},recent_ids=[self.laptop['id'],self.second['id']])
  self.assertEqual(d['products'][0]['id'],self.second['id'])
 def test_research_separate_from_catalog(self):
  sources=[{'title':'Manufacturer source','url':'https://example.com/phone','snippet':'Published specification','domain':'example.com'}]
  with patch('backend.assistant.research',return_value=(sources,'ok','A concise source-grounded summary.')) as mock:
   missing=chat('iPhone 17 Pro Max',{})
   d=chat('Research online',missing['preferences'],history=[{'role':'user','text':'iPhone 17 Pro Max'}]);self.assertEqual(d['mode'],'research');self.assertEqual(d['sources'],sources);self.assertFalse(d['products']);self.assertIn('iPhone 17 Pro Max',mock.call_args.args[0])
 def test_without_web_key(self):
  d=chat('Find latest price of iPhone 17',{});self.assertEqual(d['mode'],'research');self.assertFalse(d['sources']);self.assertIn('unavailable',d['text'])
 def test_privacy_and_caps(self):
  self.assertNotIn('user@example.com',scrub_query('Phone for user@example.com under 30000'))
  self.assertNotIn('9876543210',scrub_query('Phone 9876543210'))
  for _ in range(3):self.assertTrue(web_quota())
  self.assertFalse(web_quota())
  self.assertTrue(quota('guest-test',limit_override=1));self.assertFalse(quota('guest-test',limit_override=1))
 def test_more_distinct_results_and_no_repeat(self):
  ingest([product(i,'TestBook '+str(i)+' Laptop','Laptops',39000+i,{'ram_gb':'16','storage_gb':'512','cpu_name':'Intel Core i5'}) for i in range(10,17)])
  first=chat('Laptop under ₹50000 for coding',{})
  second=chat('Show more',first['preferences'],recent_ids=[r['id'] for r in first['products']])
  third=chat('More options',second['preferences'],recent_ids=[r['id'] for r in second['products']])
  a,b,c=({r['id'] for r in d['products']} for d in (first,second,third))
  self.assertTrue(a and b and c);self.assertFalse(a&b or a&c or b&c)
  self.assertTrue(all(r['price']<=50000 for d in (first,second,third) for r in d['products']))
 def test_browse_under_budget(self):
  d=chat('What laptops are available under ₹40000?',{})
  self.assertEqual(d['mode'],'catalog');self.assertEqual([r['id'] for r in d['products']],[self.second['id']])
 def test_correction_and_category_switch(self):
  d=chat('Laptop under ₹50000 for gaming with 16 GB RAM',{})
  d=chat('Not gaming, coding instead',d['preferences'])
  self.assertEqual(d['preferences']['priorities'],['coding'])
  self.assertEqual(d['preferences']['required'],{'ram_gb':16})
  d=chat('Actually I need a phone under ₹50000 for photos',d['preferences'])
  self.assertEqual(d['preferences']['category'],'Smartphones')
  self.assertEqual(d['preferences']['priorities'],['camera'])
  self.assertFalse(d['preferences']['required']);self.assertTrue(d['products'])
 def test_contextual_ram_and_storage(self):
  d=chat('Laptop under ₹50000 for coding',{})
  d=chat('RAM 16 GB and 512 GB SSD',d['preferences'])
  self.assertEqual(d['preferences']['category'],'Laptops')
  self.assertEqual(d['preferences']['required'],{'ram_gb':16,'min_storage_gb':512})
  self.assertEqual([r['id'] for r in d['products']],[self.laptop['id']])
 def test_ordinal_metric_and_reset(self):
  third=product(8,'TestBook 32 Laptop','Laptops',49000,{'ram_gb':'32','storage_gb':'256'})
  ingest([third])
  prior={'category':'Laptops','budget':50000,'budget_answered':True}
  ids=[self.second['id'],self.laptop['id'],third['id']]
  for question in ('Tell me about the third one','Which has highest RAM?'):
   d=chat(question,prior,recent_ids=ids);self.assertEqual(d['products'][0]['id'],third['id'])
  d=chat('Start over',prior,recent_ids=ids)
  d=chat('Compare these',d['preferences'],recent_ids=ids)
  self.assertFalse(d['products']);self.assertIsNone(d['comparison'])
 def test_named_comparison(self):
  newer=product(9,'Apple iPhone 14','Smartphones',50000,{'ram':'6 GB RAM, 128 GB inbuilt'})
  ingest([newer])
  d=chat('Compare iPhone 13 vs iPhone 14',{})
  self.assertEqual([r['id'] for r in d['comparison']['products']],[self.phone['id'],newer['id']])
  d=chat('Compare iPhone 13 vs iPhone 17 Pro Max',{})
  self.assertEqual([r['id'] for r in d['products']],[self.phone['id']])
  self.assertIn('iPhone 17 Pro Max',d['text'])
 def test_language_continuation(self):
  d=chat('50000',{'category':'Laptops'},history=[{'role':'user','text':'लैपटॉप चाहिए'}])
  self.assertEqual(d['language'],'hi')
 def test_research_uses_latest_target(self):
  src=[{'title':'Manufacturer','url':'https://example.com','snippet':'Details','domain':'example.com'}]
  with patch('backend.assistant.research',return_value=(src,'ok','')) as mock:
   chat('Research online',{'category':'Laptops','budget':50000,'priorities':['coding']},history=[{'role':'user','text':'iPhone 13'},{'role':'user','text':'Laptop for coding'}])
   self.assertIn('Laptops',mock.call_args.args[0]);self.assertNotIn('iPhone',mock.call_args.args[0])
 def test_explicit_preferences_override_wrong_model(self):
  with patch('backend.llm.AssistantModel.json',return_value={'intent':'recommend','category':'Smartphones','budget':90000,'required':{'ram_gb':8},'priorities':['gaming']}):
   d=chat('Laptop under ₹50000 with 16 GB RAM',{})
   self.assertEqual(d['preferences']['category'],'Laptops');self.assertEqual(d['preferences']['budget'],50000);self.assertEqual(d['preferences']['required']['ram_gb'],16)
 def test_languages(self):
  for q,lang in [('नमस्ते','hi'),('హలో','te'),('लैपटॉप ₹50000 कोडिंग','hi'),('ల్యాప్‌టాప్ ₹50000 కోడింగ్','te')]:
   d=chat(q,{});self.assertEqual(d['language'],lang)
if __name__=='__main__':unittest.main()
