"""Chatbot best-experience upgrades (2026-12-31): pure-logic + API tests.

No DB, no network, no retailer data. Consent-off paths must be inert and
blocked/insufficient states must stay honest.
"""
import unittest

from backend import chatbot_experience as exp
from backend.experience_api import (ConfidenceRequest, FeedbackRequest,
                                    MemoryRequest, RankRequest, StateRequest,
                                    WatchRequest, clarification, confidence,
                                    feedback, memory_delete, personal_rank,
                                    retailers, status, watches_evaluate)

PRODUCTS = [
    {"id": "1", "name": "Alpha Phone", "brand": "Alpha", "price": 30000,
     "category": "Smartphones", "rating": 4.2, "specs": {}},
    {"id": "2", "name": "Beta Phone", "brand": "Beta", "price": 20000,
     "category": "Smartphones", "rating": 4.0, "specs": {}},
    {"id": "3", "name": "Alpha Lite", "brand": "Alpha", "price": 15000,
     "category": "Smartphones", "rating": 3.1, "specs": {}},
    {"id": "4", "name": "Gamma Phone", "brand": "Gamma", "price": 12000,
     "category": "Smartphones", "rating": 4.5, "specs": {}},
]


class MemoryTests(unittest.TestCase):
    def test_no_consent_memory_not_used_for_chat(self):
        raw = {"budget": 20000, "brand": "Beta", "size": "M",
               "use_case": "coding"}
        self.assertEqual(exp.memory_for_chat(raw), {})
        summary = exp.memory_summary(raw)
        self.assertFalse(summary["consent"])
        self.assertEqual({r["field"] for r in summary["rows"]},
                         {"budget", "brand", "size", "use_case"})

    def test_consent_memory_visible_editable_deletable(self):
        raw = {"consent": True, "budget": 20000, "brand": "Beta",
               "size": "UK 9", "use_case": "running",
               "priorities": ["comfort"], "excluded_brands": ["Alpha"]}
        chat = exp.memory_for_chat(raw)
        self.assertEqual(chat["budget"], 20000)
        self.assertEqual(chat["size"], "UK 9")
        rows = exp.memory_summary(raw)["rows"]
        self.assertTrue(all(r["editable"] and r["deletable"] for r in rows))
        deleted = exp.delete_memory_field(raw, "brand")
        self.assertIsNone(deleted["brand"])
        self.assertEqual(deleted["brands"], [])
        self.assertEqual(exp.delete_memory_field(raw, "all")["budget"], None)

    def test_sanitize_bounds_and_excluded_brand_wins(self):
        mem = exp.sanitize_memory({"consent": True, "budget": -5,
                                   "brand": "Alpha",
                                   "excluded_brands": ["alpha"],
                                   "priorities": ["x"] * 30,
                                   "evil": "drop me"})
        self.assertIsNone(mem["budget"])
        self.assertIsNone(mem["brand"])
        self.assertNotIn("evil", mem)
        self.assertLessEqual(len(mem["priorities"]), 12)

    def test_merge_consent_off_disables_ranking_and_alerts(self):
        merged = exp.merge_memory(
            {"consent": True, "personal_ranking": True,
             "alerts_consent": True, "budget": 10000},
            {"consent": False})
        self.assertFalse(merged["personal_ranking"])
        self.assertFalse(merged["alerts_consent"])


class ClarificationTests(unittest.TestCase):
    def test_category_first_then_budget(self):
        self.assertEqual(exp.next_clarification({})["field"], "category")
        q = exp.next_clarification({"category": "Laptops"})
        self.assertEqual(q["field"], "budget")
        self.assertIn("Laptops", q["question"])

    def test_never_repeats_known_or_asked(self):
        state = {"category": "Clothing", "budget_max": 2000, "size": "M",
                 "use_case": "office", "brand": "Beta"}
        self.assertIsNone(exp.next_clarification(state))
        state2 = {"category": "Clothing", "budget_max": 2000,
                  "asked_questions": ["size", "use_case", "brand"]}
        self.assertIsNone(exp.next_clarification(state2))

    def test_size_beats_use_case_for_sized_category(self):
        q = exp.next_clarification({"category": "Footwear",
                                    "budget_max": 3000})
        self.assertEqual(q["field"], "size")
        q2 = exp.next_clarification({"category": "Laptops",
                                     "budget_max": 60000})
        self.assertEqual(q2["field"], "use_case")

    def test_exactly_one_question_with_options(self):
        q = exp.next_clarification({"category": "Smartphones"})
        self.assertIsInstance(q["question"], str)
        self.assertTrue(q["options"])
        self.assertGreater(q["value_score"], 0)


class FeedbackTests(unittest.TestCase):
    def test_thumbs_down_too_expensive_reranks_instantly(self):
        out = exp.apply_feedback(
            PRODUCTS, {"vote": "down", "product_id": "1",
                       "why_not": "too_expensive"},
            {"consent": True})
        ids = [p["id"] for p in out["products"]]
        self.assertNotEqual(ids[0], "1")
        self.assertTrue(out["changed"])
        self.assertEqual(out["learned"]["max_price_hint"], 30000)
        self.assertTrue(out["persisted"])
        self.assertEqual(out["memory"]["feedback"]["max_price_hint"], 30000)

    def test_wrong_brand_learns_exclusion_only_with_consent(self):
        out = exp.apply_feedback(
            PRODUCTS, {"vote": "down", "product_id": "1",
                       "why_not": "wrong_brand"}, {"consent": False})
        self.assertFalse(out["persisted"])
        self.assertEqual(out["memory"]["excluded_brands"], [])
        self.assertIn("This chat only", out["explanation"])
        ids = [p["id"] for p in out["products"]]
        self.assertLess(ids.index("2"), ids.index("3"))  # other Alpha sinks

    def test_thumbs_up_lifts_target_and_brand(self):
        out = exp.apply_feedback(PRODUCTS, {"vote": "up", "product_id": "4"},
                                 {"consent": True})
        self.assertEqual(out["products"][0]["id"], "4")
        self.assertEqual(out["learned"]["liked_brands"], ["Gamma"])

    def test_invalid_feedback_unchanged_and_input_not_mutated(self):
        before = [dict(p) for p in PRODUCTS]
        out = exp.apply_feedback(PRODUCTS, {"vote": "meh"}, {})
        self.assertFalse(out["changed"])
        self.assertEqual(PRODUCTS, before)
        self.assertEqual(len(out["why_not_reasons"]), 8)


class PersonalRankingTests(unittest.TestCase):
    def test_off_by_default_order_unchanged(self):
        for mem in ({}, {"consent": True}, {"personal_ranking": True}):
            out = exp.personal_rank(PRODUCTS, mem)
            self.assertFalse(out["enabled"])
            self.assertEqual([p["id"] for p in out["products"]],
                             ["1", "2", "3", "4"])

    def test_opt_in_explainable_bounded_boost(self):
        mem = {"consent": True, "personal_ranking": True, "brand": "Gamma",
               "budget": 20000, "use_case": "phone"}
        out = exp.personal_rank(PRODUCTS, mem)
        self.assertTrue(out["enabled"])
        self.assertEqual(out["products"][0]["id"], "4")
        top = out["products"][0]
        self.assertTrue(top["personal_rank_reasons"])
        self.assertLessEqual(abs(top["personal_boost"]), 30)


class RetailerAndReviewTests(unittest.TestCase):
    def test_retailers_all_blocked_honest_ui(self):
        payload = exp.retailer_ui_status()
        self.assertEqual(len(payload["blocked_retailers"]), 8)
        for row in payload["retailers"]:
            self.assertFalse(row["live_prices"])
            self.assertFalse(row["live_stock"])
            if row["is_retailer"]:
                self.assertIn("Not connected", row["ui_label"])
        self.assertIn("historical", payload["note"].casefold())

    def test_review_insufficient_evidence_gate(self):
        for analyzed, sources in ((0, 0), (2, 1), (4, 3), (10, 1)):
            gate = exp.review_evidence_status(analyzed, sources)
            self.assertEqual(gate["status"], "insufficient_evidence")
            self.assertFalse(gate["summary_allowed"])
        gate = exp.review_evidence_status(25, 3)
        self.assertEqual(gate["status"], "available")
        self.assertTrue(gate["summary_allowed"])
        # Bundles alone never satisfy the gate.
        self.assertFalse(exp.review_evidence_status(0, 0, 9)["summary_allowed"])

    def test_annotate_review_payload_display_status(self):
        payload = {"status": "available", "analyzed_review_count": 2,
                   "intelligence": {"source_count": 1}, "summary": []}
        out = exp.annotate_review_payload(payload)
        self.assertEqual(out["display_status"], "insufficient_evidence")
        self.assertIn("evidence_gate", out)


class ConfidenceTests(unittest.TestCase):
    def test_voice_hindi_telugu_hinglish(self):
        hi = exp.voice_confidence("मुझे फोन चाहिए", 0.92, "hi")
        self.assertEqual((hi["detected_language"], hi["band"]), ("hi", "high"))
        te = exp.voice_confidence("నాకు ఫోన్ కావాలి", None, "te")
        self.assertEqual(te["detected_language"], "te")
        self.assertEqual(te["band"], "unknown")  # never invented
        hinglish = exp.voice_confidence("mujhe phone chahiye under 20000",
                                        0.5, "auto")
        self.assertEqual(hinglish["detected_language"], "hinglish")
        self.assertEqual(hinglish["band"], "low")
        self.assertTrue(any("numbers" in w for w in hinglish["warnings"]))
        roman_te = exp.voice_confidence("naaku phone kavali", 0.8, "auto")
        self.assertEqual(roman_te["suggested_language"], "te")
        for result in (hi, te, hinglish):
            self.assertTrue(result["confirmation_required"])
            self.assertFalse(result["auto_send"])

    def test_image_confidence_never_exact(self):
        self.assertEqual(exp.image_confidence(0.95, "clip")["band"], "high")
        self.assertEqual(exp.image_confidence(0.95, "clip", margin=0.01)["band"],
                         "medium")
        low = exp.image_confidence(0.4, "legacy")
        self.assertEqual(low["band"], "low")
        self.assertFalse(low["exact_match_claimed"])
        self.assertEqual(exp.image_confidence(None)["band"], "unknown")


class AlertsAndStreamingTests(unittest.TestCase):
    WATCH = [{"product_id": "1", "name": "Alpha Phone",
              "kind": "price_drop", "target_price": 25000,
              "baseline_price": 30000}]

    def test_no_consent_no_alerts(self):
        out = exp.evaluate_watches(self.WATCH, offers=[], consent=False)
        self.assertEqual(out["status"], "consent_required")
        self.assertEqual(out["alerts"], [])

    def test_historical_offer_never_alerts(self):
        offers = [{"product_id": "1", "price": 10000, "authorized": False,
                   "live": False, "in_stock": True}]
        out = exp.evaluate_watches(self.WATCH, offers, consent=True)
        self.assertEqual(out["alerts"], [])
        self.assertEqual(out["status"], "blocked_no_authorized_feed")

    def test_authorized_live_offer_alerts(self):
        offers = [{"product_id": "1", "price": 24000, "authorized": True,
                   "live": True, "retailer": "Example"}]
        out = exp.evaluate_watches(self.WATCH, offers, consent=True)
        self.assertEqual(len(out["alerts"]), 1)
        self.assertEqual(out["alerts"][0]["kind"], "price_drop")

    def test_streaming_honesty_and_cache(self):
        self.assertTrue(exp.STREAMING_STATUS["status_streaming"])
        self.assertFalse(exp.STREAMING_STATUS["token_streaming"])
        calls = []
        payload, hit1 = exp.cached_status(
            "test-key", lambda: calls.append(1) or {"a": 1}, now=100.0)
        payload2, hit2 = exp.cached_status(
            "test-key", lambda: calls.append(1) or {"a": 2}, now=110.0)
        self.assertEqual((hit1, hit2), (False, True))
        self.assertEqual(payload, payload2)
        _, hit3 = exp.cached_status("test-key", lambda: {"a": 3}, now=1000.0)
        self.assertFalse(hit3)


class EnrichAndApiTests(unittest.TestCase):
    def test_enrich_chat_result_additive(self):
        result = {"text": "ok", "products": [dict(p) for p in PRODUCTS],
                  "preferences": {"criteria": {"category": "Smartphones",
                                               "max_price": 30000},
                                  "asked_questions": []}}
        out = exp.enrich_chat_result(
            result, {"memory": {"consent": True, "personal_ranking": True,
                                "brand": "Gamma", "budget": 20000}})
        self.assertEqual(out["text"], "ok")
        self.assertEqual(out["products"][0]["id"], "4")
        block = out["experience"]
        self.assertEqual(len(block["retailers"]["blocked"]), 8)
        self.assertFalse(block["streaming"]["token_streaming"])
        self.assertEqual(block["review_evidence"]["status"],
                         "insufficient_evidence")

    def test_api_handlers_stateless_and_honest(self):
        self.assertIn("retailers", status())
        self.assertEqual(len(retailers()["blocked_retailers"]), 8)
        q = clarification(StateRequest(state={"category": "Laptops"}))
        self.assertEqual(q["clarification"]["field"], "budget")
        fb = feedback(FeedbackRequest(
            products=PRODUCTS,
            feedback={"vote": "down", "product_id": "1",
                      "why_not": "too_expensive"}, memory={}))
        self.assertTrue(fb["changed"])
        rank = personal_rank(RankRequest(products=PRODUCTS, memory={}))
        self.assertFalse(rank["enabled"])
        deleted = memory_delete(MemoryRequest(
            memory={"consent": True, "budget": 1000, "brand": "Beta"},
            field="budget"))
        self.assertIsNone(deleted["memory"]["budget"])
        voice = confidence(ConfidenceRequest(
            kind="voice", transcript="నాకు ఫోన్ కావాలి", language="te"))
        self.assertEqual(voice["detected_language"], "te")
        # Client cannot fake an authorized feed: endpoint takes no offers.
        watch = watches_evaluate(WatchRequest(
            watches=AlertsAndStreamingTests.WATCH, consent=True))
        self.assertEqual(watch["alerts"], [])
        self.assertEqual(watch["status"], "blocked_no_authorized_feed")


if __name__ == "__main__":
    unittest.main()


class AlertRegressionTests(unittest.TestCase):
    def test_out_of_stock_and_inactive_never_alert(self):
        offer = {"product_id": "1", "price": 10000, "authorized": True,
                 "live": True, "in_stock": False}
        out = exp.evaluate_watches(AlertsAndStreamingTests.WATCH, [offer],
                                   consent=True)
        self.assertEqual(out["alerts"], [])
        inactive = [{**AlertsAndStreamingTests.WATCH[0], "active": False}]
        out2 = exp.evaluate_watches(
            inactive, [{**offer, "in_stock": True}], consent=True)
        self.assertEqual(out2["alerts"], [])
        self.assertEqual(out2["pending"][0]["status"], "inactive")
