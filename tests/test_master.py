import os,tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.catalog import ingest
from backend import master
from backend.main import app

def fixture(n,name,category,price,brand='',specs=None,**extra):
 return dict(id=f'{n:024x}',name=name,category=category,brand=brand,price=price,currency='INR',specs=specs or {},source='https://www.kaggle.com/datasets/example/fixture',license='CC0',snapshot='2025',product_url='',rating=None,**extra)
class SourceCategoryTests(unittest.TestCase):
 def test_source_categories_outweigh_heuristic_categories(self):
  from backend.taxonomy import classify
  from backend.shopping import target
  source='https://www.kaggle.com/datasets/promptcloud/flipkart-products-dataset'
  cases=[
   ('Tea','Fashion & Accessories','Tea','Groceries'),
   ('Sugar, Jaggery & Salt','Tablets','Sugar','Groceries'),
   ('Hair Care','Appliances','Shampoo','Beauty & Personal Care'),
   ('Oral Care','Groceries','Toothpaste','Beauty & Personal Care'),
   ('Floor & Other Cleaners','Beauty & Personal Care','Floor cleaner','Home & Kitchen'),
   ('Household Care|Pet Food','Groceries','Whiskas Dry Cat Food','Pet Supplies')]
  for sub,old,title,expected in cases:
   for category in (sub,old):
    with self.subTest(source_category=sub,prior_category=category):
     self.assertEqual(classify({'name':title,'category':category,'source':source,'specs':{'catalog_category':sub}})[1],expected)
  self.assertEqual(target('cat food')[0:2],('Pet Supplies','Cat Food'))
  self.assertEqual(target('dog food with rice')[0:2],('Pet Supplies','Dog Food'))

class MasterTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory()
  cls.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':cls.tmp.name+'/db.sqlite','GROQ_API_KEY':'','TAVILY_API_KEY':'','CATALOG_IMPORT_TOKEN':'test-only-import-token'})
  cls.env.start()
  rows=[fixture(1,'Puma Men Black Running Shoes Size UK 8','Fashion & Accessories',1200,'Puma',{'color':'Black','size':'8'}),
        fixture(2,'Puma Women Blue Running Shoes Size UK 7','Fashion & Accessories',1700,'Puma',{'color':'Blue','size':'7'}),
        fixture(3,'Nike Men Black Sneakers Size 8','Fashion & Accessories',1500,'Nike',{'color':'Black','size':'8'}),
        fixture(4,'Puma Men Black Running Shoes Size UK 8','Fashion & Accessories',1300,'Puma',{'color':'Black','size':'8'}),
        fixture(5,'LG 55 inches 4K LED Smart TV','Televisions',30000,'LG',{'resolution':'4K'}),
        fixture(6,'Samsung 43 inches Full HD LED Smart TV','Televisions',22000,'Samsung',{'resolution':'Full HD'}),
        fixture(7,'TV remote control for LG 55 inch Smart TV','Televisions',300,'LG'),
        fixture(8,'Apple iPhone 13 (128 GB) - Black','Smartphones',45000,'Apple',{}),
        fixture(9,'Apple iPhone 13 Pro (128 GB) - Black','Smartphones',65000,'Apple',{}),
        fixture(10,'Protective case for Apple iPhone 13','Smartphones',200,'CaseCo')]
  a=fixture(11,'Samsung Galaxy S24 (8 GB RAM, 128 GB storage)','Smartphones',40000,'Samsung',{'ram_gb':'8','storage_gb':'128'})
  a.update(rating=4.9,review_count=1)
  b=fixture(12,'Samsung Galaxy S23 (8 GB RAM, 128 GB storage)','Smartphones',40000,'Samsung',{'ram_gb':'8','storage_gb':'128'})
  b.update(rating=4.6,review_count=2000)
  ingest(rows+[a,b]);master.migrate()
  cls.client=TestClient(app,headers={'X-ShopSmart-Guest':'a'*64});cls.client.__enter__()
  cls.limit=patch('backend.main.guest_limit');cls.limit.start()
 @classmethod
 def tearDownClass(cls):
  cls.limit.stop();cls.client.__exit__(None,None,None);cls.env.stop();cls.tmp.cleanup()
 def post(self,path,body):
  r=self.client.post(path,json=body);self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_taxonomy_attributes(self):
  cats=self.client.get('/api/categories').json()
  self.assertIn('Footwear',[p['name'] for p in cats])
  a=self.client.get('/api/categories/footwear/attributes').json()
  self.assertIn('size',[p['id'] for p in a]);self.assertNotIn('ram_gb',[p['id'] for p in a])
  a=self.client.get('/api/categories/televisions/attributes').json()
  self.assertIn('screen_inches',[p['id'] for p in a]);self.assertNotIn('size',[p['id'] for p in a])
 def test_full_budget_workflow(self):
  start=self.post('/api/chat',{'message':'Puma running shoes'})
  self.assertEqual(start['preferences']['criteria']['brand'],'Puma')
  self.assertEqual(start['products'],[]);self.assertEqual(start['budget_slider']['min'],1200)
  d=self.post('/api/chat',{'message':'Apply budget','session_id':start['session_id'],'action':{'type':'budget','min_price':1000,'max_price':1800}})
  self.assertEqual(len(d['products']),2);self.assertTrue(d['comparison']);self.assertEqual(d['matching_count'],2)
  d=self.post('/api/chat',{'message':'Show only black colour','session_id':d['session_id']})
  self.assertEqual(len(d['products']),1);self.assertEqual(d['products'][0]['attributes']['colour']['value'],'Black')
  d=self.post('/api/chat',{'message':'Increase my budget by ₹500','session_id':d['session_id']})
  self.assertEqual(d['preferences']['criteria']['max_price'],2300);self.assertEqual(d['preferences']['criteria']['brand'],'Puma')
 def test_explicit_unavailable_brand(self):
  d=self.post('/api/chat',{'message':'Nike running shoes under ₹2000'})
  self.assertEqual(d['preferences']['criteria']['brand'],'Nike');self.assertFalse(d['products'])
 def test_exact_model_and_accessory(self):
  r=self.client.get('/api/products/search',params={'q':'iphon 13'}).json()
  self.assertEqual([p['name'] for p in r['items']],['Apple iPhone 13 (128 GB) - Black'])
  self.assertEqual(len(self.client.get('/api/products/search',params={'category':'Televisions'}).json()['items']),2)
 def test_price_range_and_bounds(self):
  r=self.client.get('/api/products/price-range',params={'category':'Footwear','min_price':1000,'max_price':1400}).json()
  self.assertEqual(r['count'],1);self.assertEqual(r['ranges']['INR']['min'],1200)
  self.assertEqual(self.client.get('/api/products/search',params={'min_price':2000,'max_price':1000}).status_code,422)
  d=self.post('/api/recommendations',{'category':'Footwear','min_price':1300,'max_price':1600,'attributes':{'size':'8'}})
  self.assertTrue(all(1300<=p['price']<=1600 for p in d['products']))
 def test_rating_confidence(self):
  d=self.post('/api/recommendations',{'category':'Smartphones','brand':'Samsung'})
  self.assertEqual(d['products'][0]['name'].split()[2],'S23')
 def test_compare_provenance_and_missing(self):
  d=self.post('/api/compare',{'ids':[f'{i:024x}' for i in (5,6)]})
  self.assertEqual(d['products'][0]['category'],'Televisions');self.assertIn('Recorded price',[r['label'] for r in d['rows']])
  review=next(r for r in d['rows'] if r['label']=='Review count')
  self.assertEqual(review['values'],['Not recorded','Not recorded'])
 def test_import_incremental_and_auth(self):
  body={'metadata':{'dataset':'example/new-data','license':'CC0','snapshot':'2025','original_files':['sample.csv']},'products':[{'name':'Example ceramic vase','price':399,'currency':'INR','category':'Home & Kitchen','brand':'Example','original_id':'v1','specs':{'material':'Ceramic','height_cm':'20'}}]}
  self.assertEqual(self.client.post('/api/datasets/import',json=body).status_code,403)
  for _ in range(2):
   r=self.client.post('/api/datasets/import',json=body,headers={'Authorization':'Bearer test-only-import-token'});self.assertEqual(r.status_code,200,r.text)
  d=self.client.get('/api/products/search',params={'q':'ceramic vase'}).json();self.assertEqual(d['total'],1);self.assertEqual(d['items'][0]['attributes']['height_cm']['value'],'20')
  self.assertEqual(d['items'][0]['price_kind'],'historical_dataset')
  self.assertTrue(any(x['dataset']=='example/new-data' for x in self.client.get('/api/datasets').json()))
 def test_session_isolation(self):
  sid=master.session_save(None,'alice',{'criteria':{'category':'Footwear'}})
  with self.assertRaises(PermissionError):master.session_get(sid,'bob')
  with self.assertRaises(PermissionError):master.session_get(sid,None)
 def test_unknown_products(self):
  d=self.post('/api/chat',{'message':'iPhone 99 under ₹50000'})
  self.assertFalse(d['products'])
 def test_product_details(self):
  d=self.client.get('/api/products/'+f'{5:024x}').json()
  self.assertEqual(d['image'],None);self.assertEqual(d['review_count'],None);self.assertEqual(d['price'],30000)
if __name__=='__main__':unittest.main()
