"""V5 multi-retailer architecture tests.

No network, no DB, no retailer data: blocked adapters must stay blocked,
the historical adapter is labelled historical, variant merging must have
zero incorrect merges on these fixtures, and best picks must respect
mandatory constraints without fabricating evidence.
"""
import unittest
from datetime import datetime, timedelta, timezone

from backend.best_picks import (INSUFFICIENT_REVIEW_EVIDENCE, analyze_reviews,
                                discount_verified, extract_constraints,
                                is_stale, price_freshness, price_per_unit,
                                select_best, total_cost)
from backend.offers import (NormalizedIdentity, Offer, dedupe_offers,
                            group_offers_by_identity, identity_key,
                            valid_gtin, variants_compatible)
from backend.retailers import (AdapterBlockedError, AdapterConfig,
                               AdapterOutageError, BlockedRetailerAdapter,
                               CircuitBreaker, HistoricalCatalogAdapter,
                               RateLimiter, RetryPolicy, retailer_adapters,
                               retailer_status, search_all, workflow_status)

RETAILERS = ['Amazon', 'Flipkart', 'Myntra', 'AJIO', 'Croma',
             'Reliance Digital', 'Meesho', 'Tata CLiQ']
NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


def phone(pid, name, brand, price, condition='new', **specs):
    return {'id': pid, 'name': name, 'brand': brand,
            'category': 'Smartphones', 'price': price, 'currency': 'INR',
            'condition': condition, 'specs': specs}


def offer(retailer, price, **identity_kwargs):
    identity_kwargs.setdefault('brand', 'Samsung')
    identity_kwargs.setdefault('model', 'Galaxy M14')
    return Offer(identity=NormalizedIdentity(**identity_kwargs),
                 retailer=retailer, price=price, source='test_fixture',
                 freshness='observed', observed_at=NOW)


class BlockedRetailersTest(unittest.TestCase):
    def test_all_eight_blocked_and_disabled(self):
        status = {row['name']: row for row in retailer_status()}
        for name in RETAILERS:
            row = status[name]
            self.assertEqual(row['status'], 'blocked_by_authorization', name)
            self.assertFalse(row['enabled'], name)
            self.assertTrue(row['config_names'], name)
            self.assertIn('No authorized', row['reason'], name)
            # Config entries are names only, never values.
            for config_name in row['config_names']:
                self.assertRegex(config_name, r'^[A-Z][A-Z0-9_]+$')

    def test_blocked_search_raises_structured_and_never_fakes_offers(self):
        for adapter in retailer_adapters():
            with self.assertRaises(AdapterBlockedError) as caught:
                adapter.search('samsung phone')
            failure = caught.exception.to_dict()
            self.assertEqual(failure['status'], 'blocked_by_authorization')
            self.assertFalse(failure['retryable'])
            result = adapter.search_result('samsung phone')
            self.assertEqual(result['offers'], [])
            self.assertEqual(result['status'], 'blocked_by_authorization')

    def test_historical_is_only_active_adapter_and_labelled(self):
        active = [r for r in retailer_status() if r['enabled']]
        self.assertEqual([r['name'] for r in active], ['Historical Catalog'])
        self.assertEqual(active[0]['source'], 'historical_catalog')
        self.assertEqual(active[0]['freshness'], 'historical')
        self.assertFalse(active[0]['is_retailer'])


class HistoricalAdapterTest(unittest.TestCase):
    def test_injected_search_wrapped_as_historical_offers(self):
        records = [phone('1', 'Samsung Galaxy M14 Smartphone', 'Samsung',
                         13999, ram_gb=6, storage_gb=128)]
        records[0]['product_url'] = 'https://example.invalid/item/1'
        adapter = HistoricalCatalogAdapter(
            search_fn=lambda text, category=None, budget=None, limit=40: records)
        offers = adapter.search({'text': 'samsung', 'category': 'Smartphones',
                                 'budget_max': 20000})
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0].source, 'historical_catalog')
        self.assertEqual(offers[0].freshness, 'historical')
        self.assertIsNone(offers[0].retailer)
        self.assertFalse(offers[0].url_verified)
        self.assertEqual(adapter.health()['status'], 'active_historical_only')

    def test_backend_failure_is_outage_not_fabricated_offers(self):
        def boom(text):
            raise RuntimeError('db down')
        adapter = HistoricalCatalogAdapter(search_fn=boom)
        with self.assertRaises(AdapterOutageError):
            adapter.search('phone')


class OutagePartialResultsTest(unittest.TestCase):
    def test_outage_yields_partial_results_with_attribution(self):
        calls = {'n': 0}

        class FlakyAdapter(BlockedRetailerAdapter):
            def __init__(self):
                super().__init__('Flaky Fixture', ('FLAKY_API_KEY',),
                                 AdapterConfig(retry_policy=RetryPolicy(
                                     max_retries=2, backoff_base_s=0.01)))
                self.enabled = True
                self.status = 'active_fixture'

            def search(self, query):
                calls['n'] += 1
                raise AdapterOutageError(self.name, 'fixture outage')

        historical = HistoricalCatalogAdapter(search_fn=lambda text: [
            phone('1', 'Samsung Galaxy M14 Smartphone', 'Samsung', 13999)])
        result = search_all('samsung phone',
                            adapters=[historical, FlakyAdapter()],
                            sleeper=lambda delay: None)
        self.assertTrue(result['partial'])
        self.assertFalse(result['complete_failure'])
        self.assertEqual(len(result['offers']), 1)
        self.assertEqual(result['offers'][0].freshness, 'historical')
        self.assertEqual([s['name'] for s in result['sources_succeeded']],
                         ['Historical Catalog'])
        failure = result['sources_failed'][0]
        self.assertEqual(failure['retailer'], 'Flaky Fixture')
        self.assertEqual(failure['status'], 'outage')
        self.assertEqual(failure['attempts'], 3)  # 1 + 2 retries
        self.assertEqual(calls['n'], 3)
        self.assertEqual(len(failure['retry_delays_s']), 2)

    def test_default_search_reports_blocked_without_attempting(self):
        historical = HistoricalCatalogAdapter(search_fn=lambda text: [])
        result = search_all('phone', adapters=[historical])
        self.assertEqual(result['sources_blocked'], [])  # explicit list
        # Default search_all attempts enabled adapters only and reports the
        # blocked eight in sources_blocked; that path is DB-backed via the
        # historical adapter, so it is not exercised here (no DB in tests).
        # The registry contract behind it:
        self.assertEqual({r['name'] for r in retailer_status()
                          if not r['enabled']}, set(RETAILERS))

    def test_circuit_breaker_and_rate_limiter(self):
        clock = {'t': 0.0}
        breaker = CircuitBreaker(failure_threshold=2, reset_timeout_s=60,
                                 clock=lambda: clock['t'])
        breaker.record_failure()
        self.assertEqual(breaker.state, 'closed')
        breaker.record_failure()
        self.assertEqual(breaker.state, 'open')
        self.assertFalse(breaker.allow_request())
        clock['t'] = 61.0
        self.assertEqual(breaker.state, 'half_open')
        breaker.record_success()
        self.assertEqual(breaker.state, 'closed')

        limiter = RateLimiter(max_requests=2, window_s=60,
                              clock=lambda: clock['t'])
        limiter.check('Fixture')
        limiter.check('Fixture')
        with self.assertRaises(Exception) as caught:
            limiter.check('Fixture')
        self.assertEqual(caught.exception.status, 'rate_limited')


class VariantMatchingTest(unittest.TestCase):
    BASE = dict(ram_gb=6, storage_gb=128, colour='black', condition='new')

    def test_identical_variants_merge(self):
        a = offer('Amazon', 13999, **self.BASE)
        b = offer('Flipkart', 13499, **self.BASE)
        self.assertTrue(variants_compatible(a.identity, b.identity))
        groups = group_offers_by_identity([a, b])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['retailers'], ['Amazon', 'Flipkart'])
        self.assertEqual(groups[0]['best_offer'].price, 13499)

    def test_incompatible_variants_never_merge(self):
        base = NormalizedIdentity(brand='Samsung', model='Galaxy M14',
                                  **self.BASE)
        variants = [dict(self.BASE, ram_gb=8),
                    dict(self.BASE, storage_gb=256),
                    dict(self.BASE, colour='white'),
                    dict(self.BASE, condition='refurbished'),
                    dict(self.BASE, size='XL')]
        for variant in variants:
            other = NormalizedIdentity(brand='Samsung', model='Galaxy M14',
                                       **variant)
            self.assertFalse(variants_compatible(base, other), variant)
            groups = group_offers_by_identity(
                [offer('Amazon', 1, **self.BASE),
                 offer('Flipkart', 2, **variant)])
            self.assertEqual(len(groups), 2, variant)

    def test_ambiguous_unknown_discriminator_not_merged(self):
        known = offer('Amazon', 13999, **self.BASE)
        unknown_colour = offer('Flipkart', 13499,
                               **{k: v for k, v in self.BASE.items()
                                  if k != 'colour'})
        self.assertFalse(variants_compatible(known.identity,
                                             unknown_colour.identity))
        black = offer('Croma', 14000, **self.BASE)
        white = offer('Meesho', 14100, **dict(self.BASE, colour='white'))
        groups = group_offers_by_identity([unknown_colour, black, white])
        self.assertEqual(len(groups), 3)
        ambiguous = [g for g in groups if g['ambiguous']]
        self.assertEqual(len(ambiguous), 1)

    def test_gtin_strong_key_and_invalid_gtin_ignored(self):
        self.assertEqual(valid_gtin('4006381333931'), '4006381333931')
        self.assertIsNone(valid_gtin('4006381333932'))  # bad check digit
        a = NormalizedIdentity(gtin='4006381333931', colour='black')
        b = NormalizedIdentity(gtin='4006381333931')  # GTIN pins variant
        self.assertTrue(variants_compatible(a, b))
        c = NormalizedIdentity(gtin='5901234123457', colour='black')
        self.assertFalse(variants_compatible(a, c))
        # Weak identity has no key and never merges.
        weak = NormalizedIdentity(brand='Samsung')
        self.assertIsNone(identity_key(weak))
        self.assertFalse(variants_compatible(weak, weak))

    def test_dedupe_exact_duplicates_only(self):
        a = offer('Amazon', 13999, **self.BASE)
        duplicate = offer('Amazon', 13999, **self.BASE)
        other_retailer = offer('Flipkart', 13999, **self.BASE)
        other_price = offer('Amazon', 12999, **self.BASE)
        self.assertEqual(len(dedupe_offers(
            [a, duplicate, other_retailer, other_price])), 3)


class StructuredQueryTest(unittest.TestCase):
    def test_example_query(self):
        constraints = extract_constraints(
            'Best Samsung phone under ₹20,000 with good camera and battery, '
            'not refurbished')
        self.assertEqual(constraints['category'], 'Smartphones')
        self.assertEqual(constraints['preferred_brands'], ['Samsung'])
        self.assertEqual(constraints['budget_max'], 20000)
        self.assertTrue(constraints['budget_strict'])
        self.assertEqual(constraints['priorities'], ['camera', 'battery'])
        # Excluding refurbished does not verify 'new' (2026-12-30 staging gap).
        self.assertIsNone(constraints['condition'])
        self.assertIn('not verified new', constraints['condition_label'])
        self.assertEqual(constraints['excluded_conditions'], ['refurbished'])


class BestPicksTest(unittest.TestCase):
    def setUp(self):
        self.constraints = extract_constraints(
            'Best Samsung phone under ₹20,000 with good camera and battery, '
            'not refurbished')
        self.products = [
            phone('1', 'Samsung Galaxy M14 Smartphone', 'Samsung', 13999,
                  ram_gb=6, storage_gb=128, battery_mah=6000,
                  rear_camera_mp=50),
            phone('2', 'Samsung Galaxy F14 Smartphone', 'Samsung', 11999,
                  ram_gb=4, storage_gb=64, battery_mah=6000,
                  rear_camera_mp=50),
            phone('3', 'Samsung Galaxy S23 Smartphone', 'Samsung', 45000,
                  ram_gb=8, storage_gb=256, battery_mah=3900,
                  rear_camera_mp=50),
            phone('4', 'Samsung Galaxy Renewed Smartphone', 'Samsung', 8999,
                  condition='refurbished', ram_gb=8, storage_gb=128,
                  battery_mah=6000, rear_camera_mp=108),
            phone('5', 'Xiaomi Redmi Smartphone', 'Xiaomi', 9999,
                  ram_gb=6, storage_gb=128, battery_mah=5000,
                  rear_camera_mp=50),
        ]

    def test_best_overall_and_value_respect_mandatory_constraints(self):
        result = select_best(self.products, self.constraints)
        self.assertEqual(result['best_overall']['name'],
                         'Samsung Galaxy M14 Smartphone')
        self.assertIsNotNone(result['best_value'])
        self.assertNotEqual(result['best_value']['id'],
                            result['best_overall']['id'])
        for pick in [result['best_overall'], result['best_value'],
                     *result['more']]:
            self.assertLessEqual(pick['price'], 20000)
            self.assertNotEqual(pick['condition'], 'refurbished')
            self.assertEqual(pick['price_freshness'], 'historical')
            self.assertEqual(pick['review_evidence'],
                             INSUFFICIENT_REVIEW_EVIDENCE)
            self.assertIsNone(pick['purchase_url'])
        self.assertEqual(result['excluded_reasons'].get('over_budget'), 1)
        self.assertEqual(result['excluded_reasons'].get('excluded_condition'), 1)

    def test_single_and_zero_results(self):
        one = select_best(self.products[:1], self.constraints)
        self.assertIsNotNone(one['best_overall'])
        self.assertIsNone(one['best_value'])
        self.assertEqual(one['more'], [])
        zero = select_best(self.products[2:4], self.constraints)
        self.assertIsNone(zero['best_overall'])
        self.assertIsNone(zero['best_value'])
        self.assertEqual(zero['more'], [])
        self.assertIn('No product fits all your choices', zero['explanation'])
        self.assertIn('over budget', zero['explanation'])

    def test_excluded_brand_and_unknown_price_under_strict_budget(self):
        constraints = dict(self.constraints, excluded_brands=['Xiaomi'],
                           preferred_brands=[])
        unknown_price = phone('9', 'Samsung Galaxy Mystery Smartphone',
                              'Samsung', None, ram_gb=6)
        result = select_best([*self.products, unknown_price], constraints)
        names = [p['name'] for p in [result['best_overall'],
                                     result['best_value'], *result['more']]
                 if p]
        self.assertNotIn('Xiaomi Redmi Smartphone', names)
        self.assertEqual(result['excluded_reasons'].get('excluded_brand'), 1)
        self.assertEqual(result['excluded_reasons'].get(
            'price_unknown_cannot_verify_budget'), 1)

    def test_no_fabricated_pros_and_verified_url_gate(self):
        sparse = phone('7', 'Samsung Galaxy Sparse Smartphone', 'Samsung',
                       15000)
        sparse['product_url'] = 'https://example.invalid/unverified'
        result = select_best([sparse], self.constraints)
        pick = result['best_overall']
        self.assertEqual(pick['verified_attributes'], {})
        self.assertTrue(any('camera specification unknown' in u
                            for u in pick['unknowns']))
        self.assertIsNone(pick['purchase_url'])
        verified = dict(sparse, url_verified=True,
                        product_url='https://retailer.example/item')
        pick = select_best([verified], self.constraints)['best_overall']
        self.assertEqual(pick['purchase_url'],
                         'https://retailer.example/item')


    def test_offer_inputs_group_same_identity_across_retailers(self):
        base = dict(ram_gb=6, storage_gb=128, colour='black',
                    condition='new')
        offers = [offer('Amazon', 13999, **base),
                  offer('Flipkart', 13499, **base),
                  offer('Croma', 15999, **dict(base, ram_gb=8))]
        for item in offers:
            item.title = 'Samsung Galaxy M14 Smartphone'
            item.identity = NormalizedIdentity(
                brand='Samsung', model='Galaxy M14',
                specs={'battery_mah': 6000, 'rear_camera_mp': 50},
                ram_gb=item.identity.ram_gb,
                storage_gb=item.identity.storage_gb,
                colour=item.identity.colour,
                condition=item.identity.condition)
        result = select_best(offers, self.constraints)
        self.assertEqual(result['eligible_count'], 2)  # 6GB merged, 8GB apart
        self.assertEqual(result['best_overall']['price'], 15999)  # 8 GB
        self.assertEqual(result['best_value']['price'], 13499)  # merged 6 GB
        retailers = {o['retailer']
                     for o in result['best_value']['offers']}
        self.assertEqual(retailers, {'Amazon', 'Flipkart'})


class ReviewIntelligenceTest(unittest.TestCase):
    def test_empty_is_insufficient_evidence(self):
        result = analyze_reviews([])
        self.assertEqual(result['status'], 'insufficient_evidence')
        self.assertEqual(result['summary'], INSUFFICIENT_REVIEW_EVIDENCE)
        self.assertEqual(result['indicators'], [])

    def test_suspicious_indicators_are_indicators_only(self):
        reviews = [
            {'text': 'Amazing phone best ever buy now highly recommend',
             'rating': 5, 'verified_purchase': False,
             'created_at': '2026-12-01'},
            {'text': 'Amazing phone best ever buy now highly recommend',
             'rating': 5, 'verified_purchase': False,
             'created_at': '2026-12-01'},
            {'text': 'I received this free product for a review, it is great',
             'rating': 5, 'verified_purchase': False,
             'created_at': '2026-12-01'},
            {'text': 'Terrible slow broken defective worst phone ever',
             'rating': 5, 'verified_purchase': False,
             'created_at': '2026-12-01'},
            {'text': 'Good battery and smooth display for daily use',
             'rating': 5, 'verified_purchase': False,
             'created_at': '2026-12-01'},
        ]
        result = analyze_reviews(reviews)
        types = {i['type'] for i in result['indicators']}
        self.assertIn('duplicate_text', types)
        self.assertIn('incentivized_disclosure', types)
        self.assertIn('rating_text_inconsistency', types)
        self.assertIn('rating_pattern', types)
        self.assertIn('no_verified_purchases', types)
        for indicator in result['indicators']:
            self.assertEqual(indicator['severity'], 'indicator_only')
        self.assertNotIn('fake', result['summary'].casefold())

    def test_sudden_activity_indicator(self):
        reviews = [{'text': f'Decent phone number {i} works fine overall',
                    'rating': 4, 'verified_purchase': True,
                    'created_at': '2026-12-01'} for i in range(9)]
        reviews.append({'text': 'Average phone, battery is okay',
                        'rating': 3, 'verified_purchase': True,
                        'created_at': '2026-11-01'})
        types = {i['type'] for i in analyze_reviews(reviews)['indicators']}
        self.assertIn('sudden_activity', types)


class PriceIntelligenceTest(unittest.TestCase):
    def test_stale_and_freshness_labels(self):
        old = NOW - timedelta(days=30)
        self.assertTrue(is_stale(old, now=NOW))
        self.assertFalse(is_stale(NOW - timedelta(days=1), now=NOW))
        self.assertIsNone(is_stale(None, now=NOW))
        self.assertEqual(price_freshness('historical_catalog', old, now=NOW),
                         'historical')
        self.assertEqual(price_freshness('retailer:amazon', old, now=NOW),
                         'stale')
        self.assertEqual(price_freshness('retailer:amazon', NOW, now=NOW),
                         'observed')
        self.assertEqual(price_freshness('retailer:amazon', None, now=NOW),
                         'unknown')

    def test_total_cost_unit_price_and_discount_sanity(self):
        self.assertIsNone(total_cost(1000)['total'])  # delivery unknown
        self.assertEqual(total_cost(1000, 50)['total'], 1050)
        self.assertEqual(price_per_unit(500, 5, 'kg')['price_per_unit'], 100)
        self.assertIsNone(price_per_unit(500, 0))
        self.assertFalse(discount_verified(1000, 1200)['sanity_ok'])
        sane = discount_verified(2000, 1000)
        self.assertTrue(sane['sanity_ok'])
        self.assertFalse(sane['verified'])  # MRP source not verified
        self.assertTrue(discount_verified(2000, 1000,
                                          mrp_verified=True)['verified'])


class WorkflowTest(unittest.TestCase):
    def test_six_stages_pay_disabled(self):
        stages = workflow_status()
        self.assertEqual([s['label'] for s in stages],
                         ['Ask', 'Understand', 'Search retailers',
                          'Smart Filter', 'Instant Result',
                          'Optional Secure Pay'])
        pay = stages[-1]
        self.assertEqual(pay['status'], 'disabled')
        self.assertIn('No stored credentials', pay['detail'])
        self.assertIn('no automatic orders', pay['detail'])
        self.assertEqual(stages[2]['status'], 'historical_catalog_only')


if __name__ == '__main__':
    unittest.main()
