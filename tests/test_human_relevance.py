import unittest
from scripts.score_human_relevance import score
class HumanRelevanceTests(unittest.TestCase):
 def test_unlabeled_rejected(self):
  with self.assertRaises(ValueError):score([{'query':'q','items':[{'id':'x','grade':None}]}],[{'query':'q','products':[{'id':'x'}]}])
 def test_known_arithmetic_fixture_only(self):
  r=score([{'query':'q','items':[{'id':'a','grade':3},{'id':'b','grade':0}]}],[{'query':'q','products':[{'id':'a'},{'id':'b'}]}])
  self.assertEqual(r['precision_at_5'],.2);self.assertEqual(r['ndcg_at_5_on_judged_candidates'],1);self.assertIsNone(r['recall_at_5'])
 def test_mismatched_query_and_products_rejected(self):
  with self.assertRaises(ValueError):score([{'query':'q','items':[{'id':'a','grade':3}]}],[{'query':'q','products':[{'id':'b'}]}])
