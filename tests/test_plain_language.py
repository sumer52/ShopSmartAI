"""Plain-language readability: every chat intent, all four languages."""
import unittest

from backend import plain_language as plain
from backend.advisor import KNOWLEDGE, LOCAL as ADVISOR_LOCAL
from backend.assistant import COPY
from backend.chatbot_experience import (next_clarification,
                                        review_evidence_status,
                                        voice_confidence, image_confidence,
                                        evaluate_watches, apply_feedback,
                                        personal_rank)
from backend.knowledge_local import EXTRA
from backend.v3 import LOCAL as V3_LOCAL, pros_cons, tradeoffs


class StructureTests(unittest.TestCase):
    def test_product_answer_shape(self):
        text = plain.structure(
            found=['I found 12 products that match.', 'Here are the best 5.'],
            why=['Top pick: Alpha Phone — ₹10,000.'],
            price_note=True, next_step=True)
        for heading in ('What I found:', 'Why:', 'Price note:', 'Next step:'):
            self.assertIn(heading, text)
        self.assertIn('historical', text)  # honesty kept, in plain words
        self.assertEqual(plain.readability_issues(text), [])

    def test_all_languages_have_headings_and_price_note(self):
        for lang in plain.LANGS:
            text = plain.structure(found='Alpha Phone', why='Fits your budget.',
                                   price_note=True, next_step=True, lang=lang)
            self.assertIn(plain.HEADINGS[lang]['found'], text)
            self.assertIn('historical', text)
            self.assertEqual(plain.readability_issues(text), [], lang)

    def test_bullets_capped(self):
        lines = plain.bullets([f'Point {i}' for i in range(12)])
        self.assertLessEqual(len(lines), plain.MAX_BULLETS)

    def test_one_question_only(self):
        self.assertEqual(
            plain.one_question('What is your budget? Which brand?'),
            'What is your budget?')

    def test_no_match_is_clear(self):
        text = plain.structure(
            found='I found no products for smartphones, under ₹5,000.',
            why='I did not change any of your choices.', price_note=False,
            next_step='Change one thing below, like the budget or brand.')
        self.assertEqual(plain.readability_issues(text), [])
        self.assertIn('Next step:', text)


class SpecTests(unittest.TestCase):
    def test_readable_specs_no_raw_keys(self):
        lines = plain.readable_specs(
            {'ram_gb': '8', 'battery_mah': '5000', 'screen_inches': '6.5',
             'product_id': 'a' * 24, 'dataset': 'kaggle', 'sku': 'XYZ'}, 4)
        self.assertEqual(lines, ['RAM: 8 GB', 'Battery: 5,000 mAh',
                                 'Screen size: 6.5 inch'])
        for line in lines:
            self.assertNotIn('_', line)

    def test_spec_labels(self):
        self.assertEqual(plain.spec_label('refresh_rate_hz'), 'Refresh rate')
        self.assertEqual(plain.spec_label('noise_cancellation'),
                         'Noise cancellation')
        self.assertNotIn('_', plain.spec_label('some_new_key'))

    def test_plainify_removes_jargon_and_ids(self):
        dirty = ('Recorded catalog specification unknown (not recorded). '
                 'Historical dataset price; shortlist id '
                 + 'a' * 24 + ' implausible.')
        clean = plain.plainify(dirty)
        self.assertEqual(plain.readability_issues(clean), [], clean)


class CopyCorpusTests(unittest.TestCase):
    """Every canned message in every language passes readability."""

    def test_assistant_copy_all_languages(self):
        for lang, copy in COPY.items():
            for key, value in copy.items():
                text = value.format(count=100, categories=5,
                                    category='laptops', name='Alpha',
                                    price='₹10,000')
                issues = [i for i in plain.readability_issues(text)
                          if 'exact documented' not in text]
                self.assertEqual(issues, [], (lang, key, text))

    def test_knowledge_answers_short(self):
        for term, answer in KNOWLEDGE.items():
            self.assertEqual(plain.readability_issues(answer), [], term)
            self.assertLessEqual(len(plain.sentences(answer)), 4, term)
        for lang, terms in list(ADVISOR_LOCAL.items()) + list(EXTRA.items()):
            for term, answer in terms.items():
                self.assertEqual(plain.readability_issues(answer), [],
                                 (lang, term))

    def test_v3_local_phrases(self):
        for lang, phrases in V3_LOCAL.items():
            for key, value in phrases.items():
                self.assertEqual(plain.readability_issues(value), [],
                                 (lang, key, value))
            # Clarification phrases ask exactly one question.
            self.assertEqual(phrases['clarify'].count('?'), 1, lang)
            self.assertEqual(phrases['budget'].count('?'), 1, lang)

    def test_experience_messages(self):
        gate = review_evidence_status(1, 1)
        self.assertEqual(gate['label'], 'Not enough reviews')
        self.assertEqual(plain.readability_issues(gate['message']), [])
        voice = voice_confidence('laptop 60000', 0.4)
        for warning in voice['warnings']:
            self.assertEqual(plain.readability_issues(warning), [])
        image = image_confidence(0.95, 'clip')
        self.assertEqual(plain.readability_issues(image['message']), [])
        watches = evaluate_watches([], consent=False)
        self.assertEqual(plain.readability_issues(watches['message']), [])
        clar = next_clarification({'category': 'Laptops'})
        self.assertEqual(clar['question'].count('?'), 1)

    def test_feedback_and_personal_messages(self):
        products = [{'id': '1', 'brand': 'Alpha', 'price': 100},
                    {'id': '2', 'brand': 'Beta', 'price': 200}]
        out = apply_feedback(products, {'vote': 'down', 'product_id': '1',
                                        'why_not': 'too_expensive'})
        self.assertEqual(plain.readability_issues(out['explanation']), [])
        ranked = personal_rank(products, {'consent': True,
                                          'personal_ranking': True,
                                          'brand': 'Alpha'})
        self.assertEqual(plain.readability_issues(ranked['explanation']), [])

    def test_pros_cons_and_tradeoffs_plain(self):
        product = {'specs': {'ram_gb': '8', 'storage_gb': '128'},
                   'rating': 4.2, 'review_count': None, 'images': [],
                   'warranty': None}
        out = pros_cons(product)
        for item in out['advantages'] + out['limitations']:
            self.assertEqual(plain.readability_issues(item['fact']), [])
            self.assertNotIn('_', item['fact'])


class ReadabilityGateTests(unittest.TestCase):
    def test_long_sentence_flagged(self):
        text = ' '.join(['word'] * 30) + '.'
        self.assertTrue(any('long sentence' in i
                            for i in plain.readability_issues(text)))

    def test_jargon_flagged(self):
        for term in ('historical dataset', 'shortlist', 'implausible',
                     'insufficient evidence', 'score_breakdown'):
            self.assertTrue(plain.readability_issues(f'This is {term}.'),
                            term)


if __name__ == '__main__':
    unittest.main()
