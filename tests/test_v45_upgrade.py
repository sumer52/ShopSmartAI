import unittest
from datetime import datetime,timezone
from backend import master,review_rank,retailer,semantic,advisor
from backend.meaning import use_case
import test_v4_advisor as fixture

class V45Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.V4Test.setUpClass();cls.client=fixture.V4Test.client
 @classmethod
 def tearDownClass(cls):fixture.V4Test.tearDownClass()
 def test_01_ingest_review_rank_and_isolation(self):
  review_rank.init_storage();pid=f'{1:024x}';url='https://www.flipkart.com/test-phone/p/itmabc123'
  offer={'retailer':'Flipkart','external_id':'fixture-trusted','canonical_product_id':pid,'title':'Samsung Galaxy A14 5G','category':'Smartphones','brand':'Samsung','price':18000,'product_url':url,'observed_at':datetime.now(timezone.utc).isoformat(),'authorization_ref':'TEST DATA ONLY'}
  wrong={**offer,'external_id':'wrong','canonical_product_id':f'{2:024x}'}
  self.assertEqual(retailer.ingest([wrong],authorization_confirmed=True)['accepted'],0)
  self.assertEqual(retailer.ingest([offer],authorization_confirmed=True)['accepted'],1)
  base={'retailer':'Flipkart','external_id':'fixture-trusted','canonical_product_id':pid,'source_url':url,'authorization_ref':'TEST DATA ONLY','rating':5}
  rows=[{**base,'external_review_id':str(i),'review_text':'Battery lasts a whole day, but screen is dim in sunlight.'} for i in range(6)]
  with self.assertRaises(PermissionError):review_rank.ingest(rows)
  self.assertEqual(review_rank.ingest(rows,authorization_confirmed=True)['accepted'],6)
  self.assertEqual(review_rank.ingest(rows,authorization_confirmed=True)['duplicates'],6)
  self.assertEqual(len(review_rank.ingest([{**rows[0],'review_text':'changed content'}],authorization_confirmed=True)['rejected']),1)
  self.assertEqual(len(review_rank.ingest([{**base,'external_review_id':'bad','canonical_product_id':f'{2:024x}','review_text':'not matched'}],authorization_confirmed=True)['rejected']),1)
  r=review_rank.read_summary(pid);self.assertEqual(r['analyzed_reviews'],6);self.assertNotIn('audit',r)
  evidence=review_rank.ranking_evidence({'category':'Smartphones','brand':'Samsung','max_price':20000,'currency':'INR'})
  self.assertIn(pid,evidence);self.assertLess(review_rank.rating_multiplier(evidence[pid]),1)
  self.assertEqual(review_rank.rating_multiplier({'analyzed':4,'suspicious':4}),1)
  self.assertEqual(review_rank.status()['reviews_analyzed'],6)
 def test_02_semantic_hard_filters(self):
  for q in ('good battery life','बैटरी बैकअप','బ్యాటరీ బ్యాకప్'):
   d=semantic.search(q,{'category':'Smartphones','brand':'Samsung','max_price':20000,'currency':'INR','attributes':{'network':'5G'}},3)
   self.assertEqual(d['model'],'documented-concept-v1');self.assertTrue(d['items'])
   self.assertEqual([x['id'] for x in d['items']],[f'{1:024x}'])
  self.assertIsNone(use_case('not gaming'))
  self.assertEqual(use_case('గేమింగ్ కోసం'),'gaming')
  self.assertEqual(use_case('programming laptop'),'coding')
  self.assertEqual(semantic.search('unknown phrase',{'category':'Smartphones'})['status'],'blocked')
 def test_03_localized_terms(self):
  for lang,suffix in [('hi','क्या है'),('hinglish','kya hai'),('te','అంటే ఏమిటి')]:
   for term in ('gpu','refresh rate','storage','ois'):
    self.assertEqual(advisor.local_decision(term+' '+suffix,lang),('shopping_knowledge',advisor.LOCAL[lang][term]))
 def test_04_archive_status(self):
  self.assertEqual(self.client.get('/api/v3/archive-status').json()['total'],0)
 def test_05_archive_literal_filters(self):
  from pathlib import Path
  sql=Path('backend/migrations/v45_historical_archive.sql').read_text()
  with master.transaction() as c:
   for statement in sql.split(';'):
    if statement.strip():c.execute(statement)
   master.q(c,'INSERT INTO retailer_archive_sources_v45 VALUES (?,?,?,?,?,?)',('fixture','https://www.kaggle.com/datasets/example/fixture','CC0','2024-01-01','hash','test fixture'))
   for i,brand,price in [('a','Samsung',15000),('b','Samsung',25000),('c','Motorola',12000),('d','Samsung',None)]:
    master.q(c,'INSERT INTO retailer_archive_variants_v45 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',('fixture',i,'Smartphones',None,brand+' Fixture',brand,'Fixture','Black','8 GB','128 GB',price,None,'INR','https://evil.example/test'))
  r=self.client.get('/api/v3/archive-search',params={'category':'Smartphones','q':'Fixture','brand':'Samsung','max_price':20000})
  self.assertEqual(r.status_code,200);d=r.json();self.assertEqual(d['total'],1);self.assertEqual(d['items'][0]['historical_price'],15000);self.assertIsNone(d['items'][0]['recorded_product_url']);self.assertIsNone(d['items'][0]['availability'])
  self.assertEqual(self.client.get('/api/v3/archive-search',params={'category':'Smartphones','q':'%'}).json()['total'],0)
  self.assertEqual(self.client.get('/api/v3/archive-search',params={'category':'Smartphones','limit':1,'offset':1}).json()['total'],4)
  self.assertEqual(self.client.get('/api/v3/archive-search',params={'category':'TVs'}).status_code,422)

 def test_06_generic_duplicates_are_not_suspicious(self):
  from backend.review_intelligence import analyze
  result=analyze([('a','Good product','fixture'),('b','Good product','fixture'),('c','Great','fixture')])
  self.assertEqual(result['credibility_counts'].get('potentially suspicious',0),0)
  self.assertNotIn('duplicate text',result['suspicious_patterns'])
