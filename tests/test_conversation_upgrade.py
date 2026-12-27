"""Regression coverage for shopping follow-ups, strict filters and source grounding."""
import test_rag
import unittest
from test_rag import product
from backend.assistant import chat
from backend.catalog import ingest
from unittest.mock import patch

class ConversationUpgradeTests(unittest.TestCase):
    setUp = test_rag.RAGTests.setUp
    tearDown = test_rag.RAGTests.tearDown

    def test_cheaper_alternatives_keep_context(self):
        alternate = product(10, 'BudgetBook Laptop', 'Laptops', 29000, {'ram_gb':'16','storage_gb':'512'})
        ingest([alternate])
        prior = {'category':'Laptops','budget':50000,'budget_answered':True,'use_case':'coding','priorities':['coding']}
        result = chat('Show cheaper options', prior, recent_ids=[self.laptop['id'],self.second['id']])
        self.assertEqual([x['id'] for x in result['products']], [alternate['id']])
        self.assertLess(result['preferences']['budget'], 35000)
        self.assertEqual(result['preferences']['priorities'], ['coding'])
        self.assertIn('cheaper than', result['text'])

    def test_compare_requested_ordinals_and_preserve_original_list(self):
        third = product(11, 'FastBook Laptop', 'Laptops', 48000, {'ram_gb':'32','storage_gb':'512'})
        ingest([third])
        ids = [self.second['id'],self.laptop['id'],third['id']]
        prior = {'category':'Laptops','result_ids':ids}
        a = chat('Compare first and third', prior)
        self.assertEqual([p['id'] for p in a['comparison']['products']], [ids[0],ids[2]])
        b = chat('Tell me about the second one', a['preferences'])
        self.assertEqual(b['products'][0]['id'], ids[1])
        c = chat('Show the third one', b['preferences'])
        self.assertEqual(c['products'][0]['id'], ids[2])

    def test_compare_both(self):
        a = chat('Compare both', {'category':'Laptops','result_ids':[self.laptop['id'],self.second['id']]})
        self.assertEqual(len(a['comparison']['products']),2)

    def test_strict_brand(self):
        samsung = product(12,'Samsung Galaxy S23','Smartphones',35000,{'ram':'8 GB RAM'})
        ingest([samsung])
        a = chat('Only Samsung', {'category':'Smartphones','budget':50000,'budget_answered':True,'use_case':'General use'})
        self.assertEqual([p['id'] for p in a['products']], [samsung['id']])
        self.assertTrue(a['preferences']['brand_only'])
        b = chat('Any brand', a['preferences'])
        self.assertNotIn('brand_only', b['preferences'])
        self.assertNotIn('brand', b['preferences'])

    def test_purchase_link_clarification(self):
        prior={'category':'Laptops','result_ids':[self.laptop['id'],self.second['id']]}
        a=chat('Where can I buy it?',prior)
        self.assertTrue(a['preferences']['pending_purchase'])
        self.assertIn('Which product',a['text'])
        source=[{'title':'Retailer source','url':'https://example.com/item','snippet':'Retail listing','domain':'example.com'}]
        with patch('backend.assistant.research',return_value=(source,'ok','')) as mock:
            b=chat('Second one',a['preferences'])
            self.assertEqual(b['mode'],'research')
            self.assertIn(self.second['name'],mock.call_args.args[0])
            self.assertIn('purchase link',mock.call_args.args[0])
            self.assertNotIn('pending_purchase',b['preferences'])

    def test_explicit_purchase_search_does_not_invent_products(self):
        with patch('backend.assistant.research',return_value=([], 'not_configured','')) as mock:
            result=chat('Where can I buy iPhone 13?',{})
            self.assertEqual(result['mode'],'research')
            self.assertFalse(result['products'])
            self.assertIn('purchase link',mock.call_args.args[0])

    def test_budget_to_adjustment_keeps_context(self):
        result=chat('Change budget to 40000', {'category':'Laptops','budget':50000,'budget_answered':True,'use_case':'coding','priorities':['coding']})
        self.assertEqual(result['preferences']['budget'],40000)
        self.assertTrue(result['products'])
        self.assertTrue(all(x['price'] <=40000 for x in result['products']))
