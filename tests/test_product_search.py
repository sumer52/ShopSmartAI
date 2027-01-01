import os,tempfile,unittest
from unittest.mock import patch
from backend.catalog import ingest
from backend.product_search import search_catalog
from backend.assistant import chat
from backend.main import compare,CompareRequest
from fastapi import HTTPException,Request

def item(n,name,category,price=1000):
    return dict(id=f'{n:024x}',name=name,category=category,brand=name.split()[0],price=price,currency='INR',specs={},source='https://www.kaggle.com/datasets/example/fixture',license='CC0',snapshot='2025',product_url='',rating=None)

class SearchRegressionTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':self.dir.name+'/t.sqlite','GROQ_API_KEY':'','TAVILY_API_KEY':''});self.env.start()
        self.phone=item(1,'Apple iPhone 13 (128GB)','Smartphones',43900)
        self.pro=item(2,'Apple iPhone 13 Pro','Smartphones',60000)
        self.case=item(3,'Power Bank for Apple iPhone 13','Smartphones')
        self.wrong=item(4,'LG Monitor 99% compatible with iPhone 13','Smartphones')
        self.dress=item(5,'Linen summer dress','Fashion & Accessories',1500)
        self.shoe=item(6,'Running shoes','Fashion & Accessories',1400)
        self.expensive=item(7,'Evening dress','Fashion & Accessories',4000)
        self.headphones=item(8,'Wireless headphones','Headphones',1200)
        self.splitter=item(9,'Headphones audio jack splitter','Headphones',200)
        ingest([self.phone,self.pro,self.case,self.wrong,self.dress,self.shoe,self.expensive,self.headphones,self.splitter])
    def tearDown(self):
        self.env.stop();self.dir.cleanup()
    def test_model_not_accessory(self):
        self.assertEqual([r['id'] for r in search_catalog('iPhone 13')],[self.phone['id']])
    def test_typos_do_not_change_numeric_model(self):
        self.assertEqual([r['id'] for r in search_catalog('iphon 13')],[self.phone['id']])
        self.assertFalse(search_catalog('iPhone 99'))
        self.assertEqual([r['id'] for r in search_catalog('iPhone13')],[self.phone['id']])
    def test_type_and_budget(self):
        self.assertEqual([r['id'] for r in search_catalog('dress',budget=2000)],[self.dress['id']])
        d=chat('Find a dress under ₹2000',{})
        self.assertEqual([r['id'] for r in d['products']],[self.dress['id']])
        self.assertEqual(d['preferences']['product_type'],'dress')
    def test_type_persists_budget_followup(self):
        d=chat('Find a dress',{});d=chat('₹2000',d['preferences'])
        self.assertEqual([r['id'] for r in d['products']],[self.dress['id']])
    def test_headphone_splitter_excluded(self):
        self.assertEqual([r['id'] for r in search_catalog('headphones')],[self.headphones['id']])
    def test_compare_order(self):
        from backend.master import migrate
        migrate()
        request=Request({'type':'http','headers':[]})
        self.assertEqual([r['id'] for r in compare(CompareRequest(ids=[self.phone['id'],self.dress['id']]),request,None)['products']],[self.phone['id'],self.dress['id']])
        with self.assertRaises(HTTPException):compare(CompareRequest(ids=[self.phone['id'],self.phone['id']]),request,None)
    def test_no_fake_catalog_matches(self):
        self.assertFalse(chat('iPhone 99',{})['products'])
        with patch('backend.llm.AssistantModel.json',return_value={'intent':'general','answer':'Invented product'}):
            self.assertFalse(chat('Find imaginary Z999',{})['products'])
            self.assertNotIn('Invented product',chat('Find imaginary Z999',{})['text'])
    def test_explicit_named_search(self):
        self.assertEqual([r['id'] for r in chat('Find Linen summer dress under ₹2000',{})['products']],[self.dress['id']])
