import unittest
from backend.product_search import match_score, relevance_key, tokens
from backend.identity import accessory_subtype, parse_accessory_query, filter_exact_accessory, cached_primary_identity

class ChatAccuracyTests(unittest.TestCase):
    def test_samsung_phone_matches_real_phone_without_phone_word(self):
        phone={'name':'Samsung Galaxy M35 5G','brand':'Samsung','category':'Smartphones','price':15999}
        card={'name':'Samsung EVO Plus Micro SDXC for Smart Phones','brand':'Samsung','category':'Computer Accessories','price':649}
        self.assertIsNotNone(match_score(tokens('Samsung phone'),phone))
        self.assertLess(relevance_key(tokens('Samsung phone'),phone,'Samsung phone'),
                        relevance_key(tokens('Samsung phone'),card,'Samsung phone'))
    def test_phone_charger_is_not_powerbank(self):
        self.assertEqual(parse_accessory_query('phone charger')['kind'],'charger')
        self.assertEqual(accessory_subtype('URBN 10000mAh Power Bank'),'powerbank')
        rows=[{'name':'URBN Power Bank for Phone'},{'name':'Stuffcool 25W Phone Charger Adapter'}]
        self.assertEqual([r['name'] for r in filter_exact_accessory(rows,'charger')],
                         ['Stuffcool 25W Phone Charger Adapter'])
        self.assertEqual(accessory_subtype('Power Bank 10000mAh'),'powerbank')
    def test_projector_not_smartphone(self):
        ident=cached_primary_identity('BIGASUO Android 5G WiFi Projector Smartphone Full HD','Smartphones')
        self.assertEqual(ident['candidate_category'],'Other Electronics')

from tests.test_audit_gaps_v4 import AuditGapHttpTests
class BundleAttributeHttpTests(AuditGapHttpTests):
    def test_comma_camera_clause_is_not_bundle(self):
        d=self.chat('20000 ke andar Samsung phone chahiye, camera accha ho')
        self.assertFalse(d.get('bundles'))
        self.assertTrue(d.get('products'))
        self.assertTrue(all(p['brand']=='Samsung' for p in d['products']))
