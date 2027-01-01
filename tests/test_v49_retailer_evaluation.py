"""Synthetic evaluator contract checks, not a retailer manipulation benchmark."""
import unittest

from scripts.evaluate_retailer_review_labels import evaluate


def row(i, text, label, *, retailer='Flipkart', sku='sku-a', pid='product-a'):
    return {'review': {'retailer': retailer, 'external_id': sku, 'external_review_id': str(i),
                       'canonical_product_id': pid, 'review_text': text,
                       'source_url': 'https://www.flipkart.com/phone/p/itm123456abcdef',
                       'authorization_ref': 'synthetic-fixture-only', 'rating': 4},
            'label': label, 'evidence_ref': 'synthetic-fixture-only'}


class RetailerEvaluatorTests(unittest.TestCase):
    def test_product_group_cues_and_rank_evidence(self):
        duplicate = 'Excellent display performance and reliable battery every single day'
        records = [row(1, duplicate, 'confirmed_manipulation'),
                   row(2, duplicate, 'confirmed_manipulation'),
                   row(3, 'Battery lasted all day on my regular commute', 'audited_nonmanipulation'),
                   row(4, 'Highly recommend to everyone, a smooth screen', 'audited_nonmanipulation'),
                   row(5, 'Screen brightness seems decent at night', 'uncertain')]
        result = evaluate(records, retailer='Flipkart', authorization_confirmed=True)
        self.assertEqual(result['cue_metrics']['confusion_matrix'], {'tp':2, 'fp':1, 'fn':0, 'tn':1})
        self.assertEqual(result['rank_eligible_metrics']['confusion_matrix'], {'tp':2, 'fp':0, 'fn':0, 'tn':2})
        self.assertEqual(result['analyzed_reviews'], 5)
        self.assertEqual(result['products_discounted'], 1)
        self.assertNotIn(duplicate, str(result))

    def test_rank_minimum_and_separate_products(self):
        text = 'Excellent display performance and reliable battery every single day'
        result = evaluate([row(1,text,'confirmed_manipulation'),
                           row(2,text,'audited_nonmanipulation',sku='sku-b',pid='product-b')],
                          retailer='Flipkart', authorization_confirmed=True)
        self.assertEqual(result['cue_metrics']['confusion_matrix'], {'tp':0,'fp':0,'fn':1,'tn':1})
        self.assertEqual(result['products_meeting_rank_minimum'], 0)

    def test_reject_unauthorized_duplicate_and_bad_mapping(self):
        r = row(1,'Good battery life on commute','uncertain')
        with self.assertRaises(PermissionError): evaluate([r], retailer='Flipkart')
        with self.assertRaises(ValueError): evaluate([r,r], retailer='Flipkart', authorization_confirmed=True)
        with self.assertRaises(ValueError):
            evaluate([r,row(2,'Average battery lasted one day','uncertain',pid='other')], retailer='Flipkart', authorization_confirmed=True)

    def test_unknown_labels_do_not_create_negatives(self):
        result = evaluate([row(1,'Good battery life on commute','uncertain')],
                          retailer='Flipkart', authorization_confirmed=True)
        self.assertIsNone(result['cue_metrics']['false_positive_rate'])
        self.assertFalse(result['has_both_audited_label_classes'])
