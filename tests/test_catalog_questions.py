"""Product-question behavior: catalog first, source attribution and no fabricated results."""
import unittest
from unittest.mock import patch
import test_rag
from test_rag import product
from backend.catalog import ingest
from backend.assistant import chat
from backend.retrieval import is_catalog_item

class CatalogQuestionTests(unittest.TestCase):
    setUp = test_rag.RAGTests.setUp
    tearDown = test_rag.RAGTests.tearDown

    def setUp(self):
        test_rag.RAGTests.setUp(self)
        self.milk = product(20, 'Sample Dairy Camel Milk', 'Dairy', 25)
        self.shampoo = product(21, 'Sample Dove Shampoo 200 ml', 'Hair Care', 180)
        self.different_shampoo = product(22, 'Sample Dove Shampoo 500 ml', 'Hair Care', 350)
        self.unrelated = product(23, 'Sample Soap', 'Hair Care', 50)
        self.sony = product(24, 'Sony WH-1000XM5 Wireless Headphones', 'Headphones', 24990)
        ingest([self.milk,self.shampoo,self.different_shampoo,self.unrelated,self.sony])

    def test_dataset_inventory_uses_live_counts_and_names(self):
        d = chat('What products are available in the Kaggle dataset?', {})
        self.assertEqual(d['mode'],'catalog')
        self.assertIn('9 historical product records',d['text'])
        self.assertIn('Dairy',d['text'])
        self.assertIn('Kaggle',d['text'])
        self.assertIn('Hair Care',d['choices'])

    def test_generic_category_presence_browses_without_budget_question(self):
        d=chat('Do you have laptops in your catalog?',{})
        self.assertEqual(d['mode'],'catalog')
        self.assertEqual(len(d['products']),2)
        self.assertIn('Kaggle',d['text'])

    def test_arbitrary_model_without_ai(self):
        d=chat('Do you have Sony WH-1000XM5?',{})
        self.assertEqual([r['id'] for r in d['products']],[self.sony['id']])
        self.assertIn('Kaggle',d['text'])

    def test_literal_food_name_across_catalog_categories(self):
        for q in ('Sample Dairy Camel Milk','Do you have Sample Dairy Camel Milk?'):
            d=chat(q,{})
            self.assertEqual([r['id'] for r in d['products']],[self.milk['id']])
            self.assertIn('Kaggle',d['text'])

    def test_product_type_and_budget_refinement(self):
        d=chat('Show me Dove shampoo',{})
        self.assertEqual({r['id'] for r in d['products']},{self.shampoo['id'],self.different_shampoo['id']})
        d=chat('Under ₹200',d['preferences'])
        self.assertEqual([r['id'] for r in d['products']],[self.shampoo['id']])
        self.assertIn('Kaggle',d['text'])

    def test_missing_product_not_replaced_with_random_item(self):
        d=chat('Do you have Imaginary Model Z999 in your catalog?',{})
        self.assertEqual(d['mode'],'catalog')
        self.assertFalse(d['products'])
        self.assertIn('exact documented match',d['text'])
        self.assertIn('Kaggle',d['text'])
        self.assertIn('Research online',d['choices'])

    def test_category_names_not_overrouted(self):
        d=chat('What products are available under ₹40000 in Laptops?',{})
        self.assertEqual(d['mode'],'catalog')
        self.assertTrue(d['products'])
        self.assertTrue(all(r['category']=='Laptops' and r['price']<=40000 for r in d['products']))

    def test_unnecessary_use_case_not_required_for_dairy(self):
        d=chat('Dairy',{})
        d=chat('₹200',d['preferences'])
        self.assertTrue(d['products'])
        self.assertEqual(d['products'][0]['category'],'Dairy')

    def test_accessory_titles_not_devices(self):
        for cat,name in [
            ('Smartwatches','Tempered Glass Screen Guard for Smartwatch'),
            ('Tablets','USB Charging Cable for Tablet'),
            ('Televisions','Remote Control Compatible with TV')]:
            self.assertFalse(is_catalog_item(product(30,name,cat,100)))

    def test_source_attribution_for_missing_and_success_no_web(self):
        with patch('backend.assistant.research') as web:
            for q in ('Do you have Sony WH-1000XM5?','Do you have Imaginary Model Z999?'):
                d=chat(q,{})
                self.assertIn('Kaggle',d['text'])
            web.assert_not_called()

    def test_feature_request_remains_recommendation(self):
        d=chat('Need laptop with 16 GB RAM',{})
        self.assertEqual(d['preferences']['category'],'Laptops')
        self.assertEqual(d['preferences']['required']['ram_gb'],16)
        self.assertIn('budget',d['text'].lower())

    def test_exact_accessory_request_does_not_return_phone(self):
        d=chat('Show me a pouch case for Apple iPhone 17 Pro Max',{})
        self.assertEqual([r['id'] for r in d['products']],[self.case['id']])
        self.assertFalse(chat('iPhone 17 Pro Max',{})['products'])

    def test_product_presence_distinguished_from_budget(self):
        d=chat('Do you have Sony WH-1000XM5 under ₹20000?',{})
        self.assertFalse(d['products'])
        self.assertIn('records exist',d['text'])

    def test_catalog_price_lookup(self):
        d=chat('What is the price of Sample Dairy Camel Milk?',{})
        self.assertEqual([r['id'] for r in d['products']],[self.milk['id']])
        self.assertIn('recorded price',d['text'])

    def test_brand_category_not_treated_as_exact_model(self):
        dell=product(26,'Dell Inspiron Laptop','Laptops',39000,{'ram_gb':'16','storage_gb':'512'})
        ingest([dell])
        d=chat('Do you have Dell laptops?',{})
        self.assertEqual([r['id'] for r in d['products']],[dell['id']])
        self.assertTrue(d['preferences']['brand_only'])

    def test_generic_named_type_all_title_words_required(self):
        shampoo=product(27,'Aveda Repair Moisturizing Shampoo','Hair Care',400)
        ingest([shampoo])
        d=chat('Do you have Aveda Shampoo?',{})
        self.assertEqual([r['id'] for r in d['products']],[shampoo['id']])

    def test_unlisted_bare_model_is_not_recommended(self):
        d=chat('Imaginary Z999',{})
        self.assertFalse(d['products'])
        self.assertIn('Kaggle',d['text'])
