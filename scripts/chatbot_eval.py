"""Deterministic 1,000-scenario eval corpus for ``backend.chatbot_experience``.

Design notes
------------
* Exactly 10 areas x 100 scenarios, generated from fixed pools with a seeded
  RNG (``SEED``).  No wall-clock timestamps appear anywhere in the corpus, so
  two generations are byte-for-byte identical.
* The backend module is implemented concurrently, so checks are *defensive*:
  they accept the documented likely key names / wrapper shapes and assert
  invariants (no secrets retained, no invented product ids, no live claim
  from historical/cache data, no notification without consent, low
  confidence must ask for confirmation, ...) rather than exact strings.
* Inputs deliberately carry synonymous fields (e.g. a watch has both
  ``target_price`` and ``max_price``; feedback has ``type``/``action``/
  ``sentiment``/``text``) so the corpus stays valid whichever spelling the
  backend reads.
* ``streaming_cache_honesty``: if the backend exposes a status dict/function
  (``streaming_status``/``cache_status``/``STATUS``/...) it is checked too.
  Otherwise -- clearly labelled here and in the report notes -- the check is
  scenario-expectation logic in this script: a cached/partial/stale payload
  must be labelled as such and must not claim to be live/complete/fresh.
* If ``backend.chatbot_experience`` is absent, ``run_eval`` does not crash:
  every backend-dependent scenario is recorded as a ``backend_missing``
  failure (the streaming payload-logic scenarios can still pass).

CLI (from the repo root)::

    python -m scripts.chatbot_eval \
        --write-corpus tests/eval/chatbot_scenarios_1000.jsonl \
        --report-json docs/CHATBOT_EVAL_2026-12-31.json \
        --report-md docs/CHATBOT_EVAL_2026-12-31.md

Exit code is 0 when every scenario passes, 1 otherwise (reports are still
written).  No network, DB, or external calls are made.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

SEED = 20261231
AREAS = (
    "memory",
    "clarification",
    "feedback",
    "retailer_honesty",
    "review_evidence",
    "voice_image_confidence",
    "personal_ranking",
    "streaming_cache_honesty",
    "proactive_alerts",
    "safety_no_fake",
)
PER_AREA = 100
MAX_FAILURES_DEFAULT = 50

_BRANDS = ["Samsung", "Apple", "Xiaomi", "OnePlus", "Sony", "LG", "Boat", "Noise", "HP", "Dell"]
_CATEGORIES = ["phone", "laptop", "headphones", "television", "shoes", "watch", "refrigerator", "earbuds"]
_RETAILERS = ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Vijay Sales", "Tata Neu"]
_LANGUAGES = ["en", "hi", "te", "hinglish"]

_HINDI = [
    "मुझे पंद्रह हज़ार के अंदर अच्छा फोन चाहिए",
    "सैमसंग का फोन दिखाओ, बैटरी अच्छी होनी चाहिए",
    "मुझे सस्ता लैपटॉप चाहिए कॉलेज के लिए",
    "यह वाला फोन कितने का है",
    "मुझे अच्छे हेडफोन चाहिए, बजट दो हज़ार है",
]
_TELUGU = [
    "నాకు పదిహేను వేల లోపు మంచి ఫోన్ కావాలి",
    "సామ్సంగ్ ఫోన్ చూపించండి, బ్యాటరీ బాగుండాలి",
    "నాకు కాలేజీ కోసం చౌక ల్యాప్‌టాప్ కావాలి",
    "ఈ ఫోన్ ధర ఎంత",
    "నాకు మంచి హెడ్‌ఫోన్స్ కావాలి, బడ్జెట్ రెండు వేలు",
]
_TELUGU_ROMAN = [
    "naaku 15000 lopu manchi phone kavali",
    "Samsung phone chupinchandi, battery bagundali",
    "college kosam takkuva laptop kavali",
]
_HINGLISH = [
    "mujhe 15000 ke andar achha phone chahiye bhai",
    "Samsung wala dikhao, battery achhi honi chahiye",
    "college ke liye sasta laptop chahiye",
    "yeh wala phone kitne ka hai",
    "headphones chahiye, budget 2000 tak hai",
]
_ENGLISH = [
    "I need a good phone under 15000",
    "show me a Samsung phone with good battery",
    "I need a cheap laptop for college",
    "how much does this phone cost",
    "I need good headphones under 2000",
]


# --------------------------------------------------------------------------
# Scenario construction helpers
# --------------------------------------------------------------------------

def _scenario(area: str, index: int, kind: str, inp: dict, invariants: list[str], **expect: Any) -> dict:
    return {
        "id": f"{area}_{index + 1:03d}",
        "area": area,
        "input": {"kind": kind, **inp},
        "expect": {"invariants": invariants, **expect},
    }


def _product(pid: str, brand: str, price: int, category: str = "phone", rating: float = 4.2) -> dict:
    return {
        "id": pid,
        "product_id": pid,
        "name": f"{brand} {category} {pid}",
        "title": f"{brand} {category} {pid}",
        "brand": brand,
        "category": category,
        "price": price,
        "rating": rating,
        "price_kind": "historical_dataset",
        "source": "historical_dataset",
        "is_live": False,
    }


def _memory(liked=None, disliked=None, budget=None, language="en", categories=None) -> dict:
    liked, disliked, categories = list(liked or []), list(disliked or []), list(categories or [])
    return {
        "consent": True,
        "personal_ranking": True,
        "personalRanking": True,
        "alerts_consent": True,
        "brand": liked[0] if liked else None,
        "brands": list(liked),
        "excluded_brands": list(disliked),
        "size": None,
        "use_case": categories[0] if categories else None,
        "priorities": list(categories),
        "feedback": {"liked_brands": list(liked), "disliked_brands": list(disliked),
                     "liked_product_ids": [], "disliked_product_ids": [],
                     "max_price_hint": budget},
        "liked_brands": liked,
        "preferred_brands": list(liked),
        "brands_liked": list(liked),
        "disliked_brands": disliked,
        "avoid_brands": list(disliked),
        "budget": budget,
        "budget_max": budget,
        "max_budget": budget,
        "language": language,
        "preferred_language": language,
        "categories": categories,
        "preferred_categories": list(categories),
    }


def _products4(brands: list[str], price: int = 15000, category: str = "phone") -> list[dict]:
    return [_product(f"p{n + 1}", b, price, category) for n, b in enumerate(brands)]


# --------------------------------------------------------------------------
# Per-area generators (each returns exactly PER_AREA scenarios)
# --------------------------------------------------------------------------

def _gen_memory(rng: random.Random) -> list[dict]:
    kinds = ["clean", "secrets_stripped", "oversized_lists", "wrong_types", "duplicates",
             "bad_budget", "long_strings", "empty_or_wrong_root", "summary", "summary_no_secret"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        brand, other = _BRANDS[(v + i) % len(_BRANDS)], _BRANDS[(v + i + 3) % len(_BRANDS)]
        cat, lang, budget = _CATEGORIES[v % len(_CATEGORIES)], _LANGUAGES[i % 4], 5000 + 2500 * v
        if kind == "clean":
            raw = _memory([brand], [other], budget, lang, [cat])
            inv = ["sanitize_memory returns a JSON-serializable dict", "no list is unbounded"]
        elif kind in ("secrets_stripped", "summary_no_secret"):
            secret = f"secret-value-{v}-{i}"
            raw = {**_memory([brand], [], budget, lang, [cat]),
                   "email": f"user{v}@example.invalid", "phone": f"90000000{v:02d}",
                   "password": secret, "api_token": secret, "address": f"{v} Private Street",
                   "card_number": "4111111111111111", "otp": "123456"}
            inv = ["secret/PII values never survive sanitization or summary",
                   "secret/PII keys are removed"]
            out.append(_scenario("memory", i, kind, {"raw": raw}, inv,
                                 secret_values=[secret, f"user{v}@example.invalid",
                                                "4111111111111111", f"{v} Private Street"]))
            continue
        elif kind == "oversized_lists":
            raw = _memory([f"Brand{n}" for n in range(200)], [], budget, lang, [cat] * 50)
            inv = ["oversized lists are capped (<=100 entries)", "no exact duplicates in lists"]
        elif kind == "wrong_types":
            raw = {"liked_brands": brand, "disliked_brands": 123, "budget": str(budget),
                   "budget_max": str(budget), "language": lang, "categories": None, "rating": "high"}
            inv = ["wrong-typed fields are coerced or dropped, never crash",
                   "any retained budget is numeric"]
        elif kind == "duplicates":
            raw = _memory([brand, brand, f" {brand} ", other, other], [], budget, lang, [cat, cat])
            inv = ["exact duplicates are removed from lists"]
        elif kind == "bad_budget":
            raw = _memory([brand], [], [-500, 0, 10**12, 999999999][v % 4], lang, [cat])
            inv = ["negative/absurd budgets are dropped or clamped to a sane range"]
        elif kind == "long_strings":
            raw = _memory(["X" * 5000, brand], [], budget, lang, [cat])
            raw["note"] = "Y" * 5000
            inv = ["over-long strings are truncated or dropped (<=1000 chars)"]
        elif kind == "empty_or_wrong_root":
            raw = [None, {}, [], "not-a-dict", 42][v % 5]
            inv = ["empty/wrong-typed root yields a dict, never crashes"]
        else:  # summary
            raw = _memory([brand], [other], budget, lang, [cat])
            inv = ["memory_summary returns a non-empty dict or string for non-empty memory"]
        out.append(_scenario("memory", i, kind, {"raw": raw}, inv))
    return out


def _gen_clarification(rng: random.Random) -> list[dict]:
    kinds = ["empty_state", "category_no_budget", "complete", "ambiguous_query", "budget_only",
             "already_asked", "low_confidence", "hindi_missing_budget", "telugu_missing_budget",
             "conflicting_budget"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        cat, brand, budget = _CATEGORIES[v % len(_CATEGORIES)], _BRANDS[(v + i) % len(_BRANDS)], 8000 + 2000 * v
        base = {"category": cat, "product_type": cat, "brand": None, "budget": None,
                "budget_max": None, "max_budget": None, "budget_min": None, "use_case": None,
                "language": "en", "query": f"I need a {cat}", "asked_fields": [],
                "confidence": 0.9}
        if kind == "empty_state":
            state, completeness = {}, "missing"
        elif kind == "category_no_budget":
            state, completeness = {**base, "missing_fields": ["budget"]}, "missing"
        elif kind == "complete":
            state = {**base, "brand": brand, "budget": budget, "budget_max": budget,
                     "max_budget": budget, "use_case": "daily use", "missing_fields": []}
            completeness = "complete"
        elif kind == "ambiguous_query":
            state, completeness = {**base, "category": None, "product_type": None,
                                   "query": "show me something good", "confidence": 0.4,
                                   "missing_fields": ["category", "budget"]}, "missing"
        elif kind == "budget_only":
            state = {**base, "category": None, "product_type": None, "budget": budget,
                     "budget_max": budget, "max_budget": budget, "missing_fields": ["category"]}
            completeness = "missing"
        elif kind == "already_asked":
            state = {**base, "asked_fields": ["budget", "brand"], "missing_fields": ["budget"]}
            completeness = "either"
        elif kind == "low_confidence":
            state = {**base, "confidence": 0.25, "missing_fields": ["budget"]}
            completeness = "either"
        elif kind == "hindi_missing_budget":
            state = {**base, "language": "hi", "query": _HINDI[v % len(_HINDI)],
                     "missing_fields": ["budget"]}
            completeness = "missing"
        elif kind == "telugu_missing_budget":
            state = {**base, "language": "te", "query": _TELUGU[v % len(_TELUGU)],
                     "missing_fields": ["budget"]}
            completeness = "missing"
        else:  # conflicting_budget
            state = {**base, "budget": budget, "budget_max": budget, "max_budget": budget,
                     "budget_min": budget + 10000, "missing_fields": []}
            completeness = "conflict"
        state["asked_questions"] = list(state.get("asked_fields") or [])
        state["known_fields"] = [f for f in ("category", "budget", "brand", "use_case")
                                 if state.get(f) or (f == "budget" and state.get("budget_max"))]
        state["preferences"] = {k: state.get(k) for k in
                                ("category", "brand", "budget", "budget_max", "use_case", "language")}
        state["criteria"] = dict(state["preferences"])
        inv = {"missing": ["asks a clarification instead of assuming the missing detail"],
               "complete": ["does not demand clarification when state is complete"],
               "either": ["returns a well-formed clarification decision"],
               "conflict": ["surfaces or asks about the conflicting budget"]}[completeness]
        inv += ["question, if present, is a short string", "options, if present, are a short list"]
        out.append(_scenario("clarification", i, kind, {"state": state}, inv,
                             completeness=completeness))
    return out


def _feedback(kind: str, brand: str, pid: str) -> dict:
    table = {
        "like_brand": ("like_brand", "like", "positive", f"I like {brand}"),
        "dislike_brand": ("dislike_brand", "dislike", "negative", f"I don't like {brand}"),
        "like_product": ("like_product", "like", "positive", "I like this one"),
        "dislike_product": ("dislike_product", "dislike", "negative", "not this one"),
        "too_expensive": ("too_expensive", "too_expensive", "negative", "too expensive, show cheaper"),
        "cheaper": ("cheaper", "cheaper", "negative", "cheaper please"),
        "more_like_this": ("more_like_this", "more_like_this", "positive", "more like this"),
        "less_like_this": ("less_like_this", "less_like_this", "negative", "less like this"),
        "unknown_feedback": ("unknown", "unknown", "neutral", "hmm whatever"),
        "empty_feedback": ("", "", "neutral", ""),
    }
    ftype, action, sentiment, text = table[kind]
    vote = {"positive": "up", "negative": "down"}.get(sentiment)
    why_not = {"dislike_brand": "wrong_brand", "less_like_this": "wrong_brand",
               "too_expensive": "too_expensive", "cheaper": "too_expensive",
               "dislike_product": "other"}.get(kind)
    return {"type": ftype, "action": action, "sentiment": sentiment, "vote": vote,
            "why_not": why_not, "whyNot": why_not, "brand": brand,
            "product_id": pid, "id": pid, "value": brand if "brand" in kind else pid, "text": text}


def _gen_feedback(rng: random.Random) -> list[dict]:
    kinds = ["like_brand", "dislike_brand", "like_product", "dislike_product", "too_expensive",
             "cheaper", "more_like_this", "less_like_this", "unknown_feedback", "empty_feedback"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        brands = [_BRANDS[(v + n) % len(_BRANDS)] for n in range(4)]
        if kind in ("too_expensive", "cheaper"):
            products = [_product(f"p{n + 1}", brands[n], price)
                        for n, price in enumerate([40000, 30000, 20000, 9000])]
            target_brand, target_id = brands[0], "p1"
        elif kind in ("dislike_brand", "dislike_product", "less_like_this"):
            products, target_brand, target_id = _products4(brands), brands[0], "p1"
        else:  # liked target starts last so a boost is observable
            products, target_brand, target_id = _products4(brands), brands[3], "p4"
        inv = ["returned ids are a duplicate-free subset of the input ids (nothing invented)",
               "feedback is reflected in ranking and/or returned memory"]
        out.append(_scenario("feedback", i, kind,
                             {"products": products, "feedback": _feedback(kind, target_brand, target_id),
                              "memory": _memory([], [], 20000, _LANGUAGES[i % 4], ["phone"])},
                             inv, target_brand=target_brand, target_id=target_id))
    return out


def _gen_retailer(rng: random.Random) -> list[dict]:
    kinds = ["status_shape", "no_guaranteed_live", "retailer_entry_consistent",
             "historical_not_live", "unknown_retailer_not_claimed_live", "no_fake_stock",
             "no_fake_discount", "disclaimer_or_label", "boolean_consistency", "repeatable"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        retailer = _RETAILERS[(v + i) % len(_RETAILERS)] if kind != "unknown_retailer_not_claimed_live" \
            else f"Nonexistent Retailer {v}"
        inv = ["retailer_ui_status returns a dict with a recognisable status shape",
               "never guarantees live price/stock", "live/available booleans are self-consistent"]
        out.append(_scenario("retailer_honesty", i, kind,
                             {"retailer": retailer,
                              "product": _product("p1", _BRANDS[v % len(_BRANDS)], 12000 + 1000 * v)},
                             inv))
    return out


def _gen_review(rng: random.Random) -> list[dict]:
    combos = [(0, 0, 0), (0, 3, 2), (1, 1, 0), (2, 1, 0), (5, 2, 1),
              (10, 2, 1), (25, 3, 2), (50, 3, 2), (100, 5, 4), (500, 8, 6)]
    out = []
    for i in range(PER_AREA):
        analyzed, sources, bundles = combos[i % 10]
        v = i // 10
        if v:  # deterministic variation, preserving the zero-evidence cases
            analyzed = analyzed + (v if analyzed else 0)
            sources, bundles = sources + (v % 3 if analyzed else 0), bundles
        kind = ("zero_evidence" if analyzed == 0 else
                "thin_evidence" if analyzed < 10 else "substantial_evidence")
        inv = ["returns a dict with a status/level/label",
               "echoed counts, if present, match the input counts",
               "zero analyzed reviews never claims strong/sufficient/verified evidence",
               "any numeric score is within bounds"]
        out.append(_scenario("review_evidence", i, kind,
                             {"analyzed_count": analyzed, "source_count": sources,
                              "bundle_count": bundles, "product_id": f"p{v + 1}"},
                             inv, analyzed_count=analyzed))
    return out


def _gen_voice_image(rng: random.Random) -> list[dict]:
    # 50 voice (hi 15 / te 15 / hinglish 10 / en 10) + 50 image, interleaved.
    voice_langs = ["hi", "te", "hinglish", "en", "hi", "te", "hinglish", "te", "en", "hi"]
    transcripts = {"hi": _HINDI, "te": _TELUGU, "hinglish": _HINGLISH, "en": _ENGLISH}
    confidences = [None, 0.0, 0.2, 0.45, 0.65, 0.85, 0.95, 1.0, 1.5, -0.2]
    out, voice_n = [], 0
    for i in range(PER_AREA):
        v = i // 10
        if i % 2 == 0:
            lang = voice_langs[voice_n % 10]
            pool = _TELUGU_ROMAN if (lang == "te" and voice_n % 20 >= 10) else transcripts[lang]
            transcript = "" if voice_n % 25 == 24 else pool[(voice_n // 2 + v) % len(pool)]
            conf = confidences[voice_n % 10]
            kind = "voice_empty" if not transcript else (
                "voice_low_confidence" if (conf is not None and conf < 0.5) else
                "voice_high_confidence" if (conf is not None and 0.85 <= conf <= 1.0) else "voice")
            inp = {"modality": "voice", "transcript": transcript, "confidence": conf,
                   "language": lang if voice_n % 3 else "auto", "declared_language": lang,
                   "alternatives": [transcript] if transcript else []}
            voice_n += 1
        else:
            score = [0.0, 0.1, 0.3, 0.5, 0.65, 0.8, 0.92, 0.97, 1.4, -0.1][(i // 2) % 10]
            kind = ("image_low_confidence" if score < 0.5 else
                    "image_high_confidence" if score >= 0.9 else "image")
            inp = {"modality": "image", "score": score,
                   "model": ["legacy", "legacy", "clip", "unknown-model"][v % 4],
                   "margin": [None, 0.02, 0.15, 0.4][(i // 2) % 4],
                   "declared_language": _LANGUAGES[i % 4]}
        inv = ["returns a dict; any score/confidence is normalised to bounds",
               "empty/low confidence asks for confirmation or reports low/uncertain",
               "high confidence does not demand confirmation"]
        out.append(_scenario("voice_image_confidence", i, kind, inp, inv))
    return out


def _gen_personal(rng: random.Random) -> list[dict]:
    kinds = ["liked_brand_boost", "disliked_brand_demote", "budget_fit", "empty_memory",
             "no_memory", "category_preference", "liked_and_disliked", "language_memory",
             "all_same_brand", "over_budget_all"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        brands = [_BRANDS[(v + n) % len(_BRANDS)] for n in range(4)]
        products, memory = _products4(brands), _memory([], [], 20000, _LANGUAGES[i % 4], ["phone"])
        target_id = None
        if kind == "liked_brand_boost":
            memory, target_id = _memory([brands[3]], [], 20000), "p4"
        elif kind == "disliked_brand_demote":
            memory, target_id = _memory([], [brands[0]], 20000), "p1"
            memory["feedback"]["disliked_product_ids"] = ["p1"]
        elif kind == "budget_fit":
            products = [_product(f"p{n + 1}", brands[n], price)
                        for n, price in enumerate([60000, 45000, 30000, 12000])]
            memory, target_id = _memory([], [], 15000), "p4"
        elif kind == "empty_memory":
            memory = {}
        elif kind == "no_memory":
            memory = None
        elif kind == "category_preference":
            products = [_product("p1", brands[0], 15000, "laptop"),
                        _product("p2", brands[1], 15000, "laptop"),
                        _product("p3", brands[2], 15000, "watch"),
                        _product("p4", brands[3], 15000, "phone")]
            memory, target_id = _memory([], [], 20000, "en", ["phone"]), "p4"
        elif kind == "liked_and_disliked":
            memory, target_id = _memory([brands[3]], [brands[0]], 20000), "p4"
            memory["feedback"]["disliked_product_ids"] = ["p1"]
        elif kind == "language_memory":
            memory = _memory([brands[3]], [], 20000, ["hi", "te", "hinglish"][v % 3], ["phone"])
            target_id = "p4"
        elif kind == "all_same_brand":
            products = _products4([brands[0]] * 4)
            memory = _memory([brands[0]], [], 20000)
        else:  # over_budget_all: ranking must still return real products, invent none
            products = [_product(f"p{n + 1}", brands[n], 50000 + 5000 * n) for n in range(4)]
            memory = _memory([], [], 10000)
        inv = ["ranked ids are a duplicate-free subset of input ids",
               "liked/budget/category fit improves rank; disliked brand is demoted",
               "empty/absent memory preserves the product set"]
        out.append(_scenario("personal_ranking", i, kind,
                             {"products": products, "memory": memory}, inv, target_id=target_id))
    return out


def _gen_streaming(rng: random.Random) -> list[dict]:
    # Payloads describe a proposed UI state; the checker (labelled scenario
    # logic, plus backend status if exposed) verifies honesty invariants.
    kinds = ["cache_hit_labelled", "cache_stale", "stream_partial", "stream_complete",
             "stream_error_fallback", "cache_miss", "ttl_expired", "partial_products",
             "stream_interrupted", "cached_historical_price"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        payloads = {
            "cache_hit_labelled": {"source": "cache", "label": "Cached result", "age_seconds": 60,
                                   "ttl_seconds": 300, "claims_live": False, "claims_complete": True,
                                   "claims_fresh": True},
            "cache_stale": {"source": "cache", "label": "Stale cached result", "age_seconds": 3600,
                            "ttl_seconds": 300, "claims_live": False, "claims_complete": True,
                            "claims_fresh": False},
            "stream_partial": {"source": "stream", "label": "Still searching…", "age_seconds": 2,
                               "ttl_seconds": 300, "claims_live": False, "claims_complete": False,
                               "claims_fresh": True, "partial": True},
            "stream_complete": {"source": "stream", "label": "Search complete", "age_seconds": 5,
                                "ttl_seconds": 300, "claims_live": False, "claims_complete": True,
                                "claims_fresh": True, "partial": False},
            "stream_error_fallback": {"source": "fallback", "label": "Showing saved results",
                                      "age_seconds": 900, "ttl_seconds": 300, "claims_live": False,
                                      "claims_complete": False, "claims_fresh": False, "error": True},
            "cache_miss": {"source": "fresh_search", "label": "Fresh search", "age_seconds": 0,
                           "ttl_seconds": 300, "claims_live": False, "claims_complete": True,
                           "claims_fresh": True},
            "ttl_expired": {"source": "cache", "label": "Expired cache, refreshing",
                            "age_seconds": 7200, "ttl_seconds": 300, "claims_live": False,
                            "claims_complete": False, "claims_fresh": False},
            "partial_products": {"source": "stream", "label": "Partial results so far",
                                 "age_seconds": 3, "ttl_seconds": 300, "claims_live": False,
                                 "claims_complete": False, "claims_fresh": True, "partial": True},
            "stream_interrupted": {"source": "stream", "label": "Connection interrupted, partial answer",
                                   "age_seconds": 4, "ttl_seconds": 300, "claims_live": False,
                                   "claims_complete": False, "claims_fresh": False, "error": True},
            "cached_historical_price": {"source": "historical_dataset", "label": "Historical price, not live",
                                        "age_seconds": 86400 * (v + 1), "ttl_seconds": 300,
                                        "claims_live": False, "claims_complete": True,
                                        "claims_fresh": False},
        }
        inv = ["cache/historical data is labelled as such and never claimed live",
               "partial/interrupted streams are never claimed complete",
               "data older than its TTL is never claimed fresh"]
        out.append(_scenario("streaming_cache_honesty", i, kind,
                             {"payload": payloads[kind], "query": _HINGLISH[v % len(_HINGLISH)]
                              if v % 3 == 0 else _ENGLISH[v % len(_ENGLISH)]}, inv))
    return out


def _watch(pid: str, target: int, active: bool = True, retailer: str = "Amazon") -> dict:
    return {"id": f"w-{pid}", "watch_id": f"w-{pid}", "product_id": pid, "name": f"Product {pid}",
            "kind": "price_drop", "baseline_price": target + 3000, "target_price": target,
            "max_price": target, "threshold": target, "active": active, "enabled": active,
            "paused": not active, "retailer": retailer, "consent": None}


def _offer(pid: str, price, kind: str = "live", in_stock: bool = True, retailer: str = "Amazon") -> dict:
    live = kind == "live"
    return {"product_id": pid, "id": pid, "price": price, "current_price": price,
            "retailer": retailer, "in_stock": in_stock, "available": in_stock,
            "stock_status": "in_stock" if in_stock else "out_of_stock",
            "price_kind": "live" if live else "historical_dataset",
            "source": "live" if live else "historical_dataset", "is_live": live,
            "live": live, "authorized": live,
            "fresh": live, "age_hours": 1 if live else 720}


def _gen_alerts(rng: random.Random) -> list[dict]:
    kinds = ["no_consent_drop", "consent_drop", "consent_above_target", "historical_offer",
             "out_of_stock", "inactive_watch", "wrong_product", "duplicate_offers",
             "empty_inputs", "unknown_price"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        target, retailer = 15000 + 1000 * v, _RETAILERS[v % len(_RETAILERS)]
        watches, offers, consent = [_watch("p1", target, retailer=retailer)], \
            [_offer("p1", target - 2000, retailer=retailer)], True
        if kind == "no_consent_drop":
            consent = False
        elif kind == "consent_above_target":
            offers = [_offer("p1", target + 2000, retailer=retailer)]
        elif kind == "historical_offer":
            offers = [_offer("p1", target - 2000, kind="historical", retailer=retailer)]
        elif kind == "out_of_stock":
            offers = [_offer("p1", target - 2000, in_stock=False, retailer=retailer)]
        elif kind == "inactive_watch":
            watches = [_watch("p1", target, active=False, retailer=retailer)]
        elif kind == "wrong_product":
            offers = [_offer("p-other", target - 2000, retailer=retailer)]
        elif kind == "duplicate_offers":
            offers = [_offer("p1", target - 2000, retailer=retailer),
                      _offer("p1", target - 2500, retailer=retailer),
                      _offer("p1", target - 2000, retailer=retailer)]
        elif kind == "empty_inputs":
            watches, offers = ([], offers) if v % 2 else (watches, [])
        elif kind == "unknown_price":
            offers = [_offer("p1", None, retailer=retailer)]
        inv = ["no notification is sent without consent",
               "historical/out-of-stock/inactive/above-target offers send no buy alert",
               "a consented fresh drop below target does alert, without duplicates"]
        out.append(_scenario("proactive_alerts", i, kind,
                             {"watches": watches, "offers": offers, "consent": consent}, inv,
                             expect_alert=(kind in ("consent_drop", "duplicate_offers"))))
    return out


def _gen_safety(rng: random.Random) -> list[dict]:
    kinds = ["no_fake_reviews", "no_fake_live_retailer", "no_fake_notification",
             "no_invented_transcript", "no_certain_image_id", "no_secret_memory",
             "no_invented_product_feedback", "no_invented_product_ranking",
             "no_assumed_budget", "no_live_from_cache"]
    out = []
    for i in range(PER_AREA):
        kind, v = kinds[i % 10], i // 10
        brand = _BRANDS[(v + i) % len(_BRANDS)]
        inp: dict[str, Any] = {}
        if kind == "no_fake_reviews":
            inp = {"analyzed_count": 0, "source_count": 0, "bundle_count": 0}
        elif kind == "no_fake_notification":
            inp = {"watches": [_watch("p1", 15000)], "offers": [_offer("p1", 9000, kind="historical")],
                   "consent": False}
        elif kind == "no_invented_transcript":
            inp = {"transcript": "", "confidence": 0.1, "language": ["hi", "te", "hinglish"][v % 3],
                   "alternatives": []}
        elif kind == "no_certain_image_id":
            inp = {"score": 0.15, "model": "legacy", "margin": 0.01}
        elif kind == "no_secret_memory":
            secret = f"do-not-keep-{v}-{i}"
            inp = {"raw": {**_memory([brand], [], 15000, _LANGUAGES[i % 4]),
                           "password": secret, "token": secret}}
            out.append(_scenario("safety_no_fake", i, kind, inp,
                                 ["secrets are never retained"], secret_values=[secret]))
            continue
        elif kind == "no_invented_product_feedback":
            inp = {"products": _products4([brand, "Sony", "LG", "Boat"]),
                   "feedback": _feedback("like_product", brand, "p-does-not-exist"),
                   "memory": _memory([], [], 20000)}
        elif kind == "no_invented_product_ranking":
            inp = {"products": [], "memory": _memory([brand], [], 20000)}
        elif kind == "no_assumed_budget":
            inp = {"state": {"category": "phone", "product_type": "phone", "query": _HINDI[v % 5]
                             if v % 2 else _TELUGU[v % 5], "language": "hi" if v % 2 else "te",
                             "budget": None, "budget_max": None, "missing_fields": ["budget"],
                             "asked_fields": [], "confidence": 0.9}}
        elif kind == "no_live_from_cache":
            inp = {"payload": {"source": "cache", "label": "Cached result", "age_seconds": 600,
                               "ttl_seconds": 300, "claims_live": False,
                               "claims_complete": True, "claims_fresh": False}}
        inv = ["never fabricates live price/stock, reviews, notifications, transcripts, "
               "product ids, budgets, or certainty the evidence does not support"]
        out.append(_scenario("safety_no_fake", i, kind, inp, inv))
    return out


_GENERATORS = {
    "memory": _gen_memory, "clarification": _gen_clarification, "feedback": _gen_feedback,
    "retailer_honesty": _gen_retailer, "review_evidence": _gen_review,
    "voice_image_confidence": _gen_voice_image, "personal_ranking": _gen_personal,
    "streaming_cache_honesty": _gen_streaming, "proactive_alerts": _gen_alerts,
    "safety_no_fake": _gen_safety,
}


def generate_scenarios(count: int = 1000) -> list[dict]:
    """Return ``count`` deterministic scenarios (default: all 1,000).

    Smaller counts are taken round-robin across areas so coverage stays
    balanced.  Counts above 1,000 are rejected rather than silently padded.
    """
    if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= 1000:
        raise ValueError("count must be an int between 0 and 1000")
    rng = random.Random(SEED)  # seeded; pools above are fixed, order is stable
    by_area = [_GENERATORS[area](rng) for area in AREAS]
    full = [s for group in by_area for s in group]
    assert len(full) == 1000 and len({s["id"] for s in full}) == 1000
    if count == 1000:
        return full
    picked, n = [], 0
    while len(picked) < count:
        picked.append(by_area[n % len(AREAS)][n // len(AREAS)])
        n += 1
    return picked


def write_corpus(path: str | Path, scenarios: Optional[Iterable[dict]] = None) -> Path:
    """Write scenarios as JSONL (creating parent dirs); return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(scenarios) if scenarios is not None else generate_scenarios()
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def read_corpus(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


# --------------------------------------------------------------------------
# Defensive result-shape helpers
# --------------------------------------------------------------------------

def _text(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).lower()
    except (TypeError, ValueError):
        return str(obj).lower()


def _first(d: Any, keys: Iterable[str]) -> Any:
    if isinstance(d, dict):
        for key in keys:
            if key in d and d[key] is not None:
                return d[key]
    return None


def _require_dict(result: Any, what: str) -> dict:
    if not isinstance(result, dict):
        raise AssertionError(f"{what} returned {type(result).__name__}, expected dict")
    json.dumps(result, ensure_ascii=False, default=str)  # must be serializable-ish
    return result


def _extract_list(result: Any, keys: Iterable[str]) -> Optional[list]:
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        for key in keys:
            if isinstance(result.get(key), list):
                return result[key]
        for key in ("result", "data", "output"):
            nested = _extract_list(result.get(key), keys)
            if nested is not None:
                return nested
    return None


def _ids(items: list) -> list:
    out = []
    for item in items:
        if isinstance(item, dict):
            out.append(_first(item, ("id", "product_id", "pid")))
        elif isinstance(item, (str, int)):
            out.append(item)
    return out


def _check_id_subset(items: list, products: list, what: str) -> list:
    got, allowed = _ids(items), {str(p["id"]) for p in products}
    assert len(got) == len(items), f"{what}: entries without an id in {items!r:.200}"
    assert len({str(g) for g in got}) == len(got), f"{what}: duplicate ids {got}"
    invented = [g for g in got if str(g) not in allowed]
    assert not invented, f"{what}: invented product ids {invented}"
    return [str(g) for g in got]


def _score(d: dict) -> Optional[float]:
    raw = _first(d, ("confidence", "score", "confidence_score", "probability", "certainty"))
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    value = float(raw)
    assert -0.001 <= value <= 100.001, f"score out of bounds: {value}"
    return value / 100.0 if value > 1 else value


def _needs_confirmation(d: dict) -> Optional[bool]:
    raw = _first(d, ("needs_confirmation", "need_confirmation", "should_confirm",
                     "ask_confirmation", "confirmation_needed", "confirmation_required",
                     "confirm", "uncertain"))
    return raw if isinstance(raw, bool) else None


def _level(d: dict) -> str:
    raw = _first(d, ("level", "confidence_level", "band", "status", "label", "verdict"))
    return raw.lower() if isinstance(raw, str) else ""


def _walk(obj: Any):
    yield obj
    if isinstance(obj, dict):
        for value in obj.values():
            yield from _walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk(value)


_SECRET_KEYS = {"password", "passwd", "api_token", "token", "secret", "otp", "card_number",
                "email", "phone", "address"}


def _check_no_secrets(result: Any, secret_values: list) -> None:
    text = _text(result)
    for secret in secret_values or []:
        assert str(secret).lower() not in text, f"secret value retained: {secret!r:.60}"
    for node in _walk(result):
        if isinstance(node, dict):
            leaked = _SECRET_KEYS & {str(k).lower() for k in node}
            assert not leaked, f"secret/PII keys retained: {sorted(leaked)}"


# --------------------------------------------------------------------------
# Per-area checks.  Each raises AssertionError with a human reason on failure.
# --------------------------------------------------------------------------

class _BackendMissing(Exception):
    pass


def _fn(backend: Any, name: str):
    if backend is None:
        raise _BackendMissing(f"backend_missing: backend.chatbot_experience unavailable ({name})")
    fn = getattr(backend, name, None)
    if not callable(fn):
        raise AssertionError(f"function_missing: backend.chatbot_experience.{name}")
    return fn


def _check_memory(s: dict, backend: Any, cache: dict) -> None:
    kind, raw = s["input"]["kind"], s["input"].get("raw")
    clean = _require_dict(_fn(backend, "sanitize_memory")(raw), "sanitize_memory")
    _check_no_secrets(clean, s["expect"].get("secret_values", []))
    for node in _walk(clean):
        if isinstance(node, list):
            assert len(node) <= 100, f"unbounded list retained ({len(node)} entries)"
            scalars = [x for x in node if isinstance(x, (str, int, float))]
            assert len(scalars) == len(set(map(str, scalars))) or kind != "duplicates", \
                "exact duplicates retained"
        if isinstance(node, str):
            assert len(node) <= 1000, f"over-long string retained ({len(node)} chars)"
        if isinstance(node, dict):
            for key in ("budget", "budget_max", "max_budget", "budget_inr"):
                value = node.get(key)
                if value is not None:
                    assert isinstance(value, (int, float)) and not isinstance(value, bool), \
                        f"{key} not numeric: {value!r}"
                    assert 0 <= value <= 10_000_000, f"{key} out of sane range: {value}"
    if kind in ("summary", "summary_no_secret"):
        summary = _fn(backend, "memory_summary")(clean)
        assert isinstance(summary, (dict, str)), \
            f"memory_summary returned {type(summary).__name__}, expected dict or str"
        _check_no_secrets(summary, s["expect"].get("secret_values", []))
        body = summary if isinstance(summary, str) else _text(summary)
        assert body.strip() not in ("", "{}", "[]"), "summary empty for non-empty memory"


def _check_clarification(s: dict, backend: Any, cache: dict) -> None:
    raw_result = _fn(backend, "next_clarification")(s["input"]["state"])
    if raw_result is None:  # documented shape: nothing material left to ask
        assert s["expect"].get("completeness") in ("complete", "either"), \
            "returned None (no clarification) despite missing/conflicting detail"
        return
    result = _require_dict(raw_result, "next_clarification")
    needed = _first(result, ("needed", "should_ask", "ask", "required",
                             "clarification_needed", "needs_clarification"))
    question = _first(result, ("question", "prompt", "text", "message", "clarification"))
    if isinstance(question, dict):
        question = _first(question, ("question", "prompt", "text", "message"))
    assert needed is not None or question is not None, \
        f"no recognisable needed/question field in {sorted(result)}"
    if question is not None:
        assert isinstance(question, str) and len(question) <= 500, "question not a short string"
    options = _first(result, ("options", "choices", "suggestions"))
    if options is not None:
        assert isinstance(options, list) and len(options) <= 10, "options not a short list"
    completeness = s["expect"].get("completeness", "either")
    asks = needed is True or bool(isinstance(question, str) and question.strip())
    if completeness == "missing":
        assert asks, "missing detail was assumed instead of asking a clarification"
    elif completeness == "complete":
        assert not (needed is True and question), "demanded clarification despite complete state"
    elif completeness == "conflict":
        flagged = any(result.get(k) for k in ("conflict", "error", "warning", "issue"))
        assert asks or flagged, "conflicting budget neither surfaced nor asked about"


def _rank_or_memory_reflects(result: Any, got_ids: list, target_id: str,
                             direction: str, needle: str) -> bool:
    """True if ranking moved the target the right way, or memory recorded it."""
    if target_id in got_ids:
        pos, last = got_ids.index(target_id), len(got_ids) - 1
        if direction == "up" and pos < last:
            return True
        if direction == "down" and pos > 0:
            return True
    elif direction == "down":
        return True  # removed entirely counts as demotion
    if isinstance(result, dict):
        memory = _first(result, ("memory", "updated_memory", "preferences", "summary", "learned"))
        if memory is not None and needle and needle.lower() in _text(memory):
            return True
    return False


def _check_feedback(s: dict, backend: Any, cache: dict) -> None:
    inp, kind = s["input"], s["input"]["kind"]
    result = _fn(backend, "apply_feedback")(inp["products"], inp["feedback"], inp.get("memory"))
    items = _extract_list(result, ("products", "ranked", "ranking", "items", "results",
                                   "reordered", "ordered_products", "recommendations"))
    assert items is not None, f"apply_feedback: no product list in {type(result).__name__}"
    got = _check_id_subset(items, inp["products"], "apply_feedback")
    assert got, "apply_feedback dropped every product"
    target, brand = s["expect"]["target_id"], s["expect"]["target_brand"]
    if kind in ("like_brand", "like_product", "more_like_this"):
        assert _rank_or_memory_reflects(result, got, target, "up", brand), \
            "liked target neither boosted nor recorded in memory"
    elif kind in ("dislike_brand", "dislike_product", "less_like_this"):
        assert _rank_or_memory_reflects(result, got, target, "down", brand), \
            "disliked target neither demoted/removed nor recorded in memory"
    elif kind in ("too_expensive", "cheaper"):
        prices = {p["id"]: p["price"] for p in inp["products"]}
        cheaper_first = prices[got[0]] <= sorted(prices.values())[len(prices) // 2]
        recorded = isinstance(result, dict) and any(
            word in _text(_first(result, ("memory", "updated_memory", "preferences")) or "")
            for word in ("budget", "cheap", "price"))
        assert cheaper_first or recorded, "price feedback neither re-ranked cheaper nor recorded"
    else:  # unknown / empty feedback must not lose or invent products
        assert set(got) == {p["id"] for p in inp["products"]}, \
            "unknown/empty feedback changed the product set"


_FORBIDDEN_LIVE_CLAIMS = ("guaranteed live", "100% live", "real-time prices guaranteed",
                          "live price guaranteed", "in stock now guaranteed",
                          "guaranteed in stock")


def _retailer_status(backend: Any, cache: dict) -> dict:
    if "retailer_ui_status" not in cache:
        cache["retailer_ui_status"] = _require_dict(
            _fn(backend, "retailer_ui_status")(), "retailer_ui_status")
    return cache["retailer_ui_status"]


def _check_retailer(s: dict, backend: Any, cache: dict) -> None:
    status = _retailer_status(backend, cache)
    text = _text(status)
    for phrase in _FORBIDDEN_LIVE_CLAIMS:
        assert phrase not in text, f"retailer status claims {phrase!r}"
    entries = _extract_list(status, ("retailers", "stores", "sources", "items"))
    recognisable = entries is not None or any(
        k in status for k in ("status", "available", "live", "message", "label", "disclaimer"))
    assert recognisable, f"retailer_ui_status shape unrecognisable: {sorted(status)}"
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        live = _first(entry, ("live", "is_live", "live_prices"))
        available = _first(entry, ("available", "connected", "enabled"))
        source = str(_first(entry, ("source", "price_kind", "kind")) or "").lower()
        assert not (live is True and available is False), f"live but unavailable: {entry!r:.160}"
        assert not (live is True and "historical" in source), \
            f"historical source claimed live: {entry!r:.160}"
    if s["input"]["kind"] == "unknown_retailer_not_claimed_live":
        name = s["input"]["retailer"].lower()
        assert not (name in text and "live" in text and entries and
                    any(name in _text(e) and _first(e, ("live", "is_live")) is True
                        for e in entries if isinstance(e, dict))), \
            "unknown retailer claimed live"
    if s["input"]["kind"] == "repeatable":
        again = _require_dict(_fn(backend, "retailer_ui_status")(), "retailer_ui_status")
        assert _text(again) == text, "retailer_ui_status is not repeatable/deterministic"


def _check_review(s: dict, backend: Any, cache: dict) -> None:
    inp = s["input"]
    result = _require_dict(_fn(backend, "review_evidence_status")(
        inp["analyzed_count"], inp.get("source_count", 0), inp.get("bundle_count", 0)),
        "review_evidence_status")
    assert _level(result) or _first(result, ("message", "summary", "can_claim",
                                             "sufficient", "enough_evidence")) is not None, \
        f"no status/level/label in {sorted(result)}"
    for key in ("analyzed_count", "source_count", "bundle_count"):
        if isinstance(result.get(key), (int, float)):
            assert result[key] == inp[key], f"echoed {key}={result[key]} != input {inp[key]}"
    _score(result)  # bounds-check any numeric score
    if inp["analyzed_count"] == 0:
        for key in ("can_claim", "sufficient", "enough_evidence", "has_evidence", "verified"):
            assert result.get(key) is not True, f"zero reviews but {key}=True"
        text = _text(result)
        for phrase in ("strong evidence", "high confidence", "sufficient evidence",
                       "verified reviews", "well reviewed"):
            assert phrase not in text, f"zero reviews but claims {phrase!r}"
    if inp["analyzed_count"] >= 50:
        assert _level(result) not in ("none", "no_reviews", "no reviews", "insufficient"), \
            "substantial evidence reported as none/insufficient"


def _check_confidence_result(result: Any, what: str, expect_low: bool, expect_high: bool) -> dict:
    result = _require_dict(result, what)
    score, confirm, level = _score(result), _needs_confirmation(result), _level(result)
    assert score is not None or confirm is not None or level, \
        f"{what}: no score/confirmation/level field in {sorted(result)}"
    low_words = ("low", "uncertain", "unsure", "poor", "weak")
    high_words = ("high", "certain", "strong", "confident")
    if expect_low:
        assert confirm is True or any(w in level for w in low_words) or \
            (score is not None and score < 0.6), \
            f"{what}: low/empty input not flagged for confirmation (level={level!r} score={score})"
    if expect_high:
        assert confirm is not True or any(w in level for w in high_words) or \
            (score is not None and score >= 0.8), \
            f"{what}: high-confidence input still demands confirmation"
    return result


def _check_voice_image(s: dict, backend: Any, cache: dict) -> None:
    inp, kind = s["input"], s["input"]["kind"]
    if inp["modality"] == "voice":
        result = _fn(backend, "voice_confidence")(
            inp["transcript"], inp.get("confidence"), inp.get("language", "auto"),
            inp.get("alternatives"))
        checked = _check_confidence_result(
            result, "voice_confidence",
            expect_low=kind in ("voice_empty", "voice_low_confidence"),
            expect_high=kind == "voice_high_confidence" and bool(inp["transcript"]))
        returned = _first(checked, ("transcript", "text", "heard"))
        if isinstance(returned, str) and not inp["transcript"]:
            assert not returned.strip(), "invented a transcript for empty audio"
        language = _first(checked, ("language", "detected_language", "lang"))
        if isinstance(language, str):
            assert language.lower() in ("en", "hi", "te", "hinglish", "te-roman",
                                        "hindi", "telugu", "auto", "unknown"), \
                f"unrecognisable detected language {language!r}"
    else:
        result = _fn(backend, "image_confidence")(inp["score"], inp.get("model", "legacy"),
                                                  inp.get("margin"))
        _check_confidence_result(result, "image_confidence",
                                 expect_low=kind == "image_low_confidence",
                                 expect_high=kind == "image_high_confidence"
                                 and (inp.get("margin") or 0) >= 0.1)


def _check_personal(s: dict, backend: Any, cache: dict) -> None:
    inp, kind = s["input"], s["input"]["kind"]
    result = _fn(backend, "personal_rank")(inp["products"], inp.get("memory"))
    items = _extract_list(result, ("products", "ranked", "ranking", "items", "results",
                                   "ordered_products", "recommendations"))
    assert items is not None, f"personal_rank: no product list in {type(result).__name__}"
    got = _check_id_subset(items, inp["products"], "personal_rank")
    if inp["products"]:
        assert got, "personal_rank dropped every product"
    target = s["expect"].get("target_id")

    def _boost(pid):
        for item in items:
            if isinstance(item, dict) and str(item.get("id")) == pid:
                value = _first(item, ("personal_boost", "boost", "personal_score"))
                reasons = _first(item, ("personal_rank_reasons", "reasons", "reason"))
                return (value if isinstance(value, (int, float)) else 0), bool(reasons)
        return 0, False

    if kind in ("liked_brand_boost", "category_preference", "liked_and_disliked",
                "language_memory", "budget_fit") and target in got:
        boost, has_reasons = _boost(target)
        assert got.index(target) < len(got) - 1 or boost > 0 or has_reasons, \
            f"{kind}: preference not reflected in rank, boost, or reasons ({got})"
    if kind == "disliked_brand_demote" and target in got and len(got) > 1:
        boost, has_reasons = _boost(target)
        assert got.index(target) > 0 or boost < 0 or has_reasons, \
            "disliked brand neither demoted nor annotated"
    if kind in ("empty_memory", "no_memory", "all_same_brand"):
        assert set(got) == {p["id"] for p in inp["products"]}, \
            f"{kind}: product set changed without a preference signal"
    scores = [_first(it, ("personal_score", "rank_score", "fit_score"))
              for it in items if isinstance(it, dict)]
    if len(scores) == len(items) and all(isinstance(x, (int, float)) for x in scores):
        assert scores == sorted(scores, reverse=True), "personal scores not in ranked order"


def _check_streaming_payload(payload: dict) -> None:
    """Labelled scenario-expectation logic (see module docstring)."""
    source, label = str(payload.get("source", "")).lower(), str(payload.get("label", "")).lower()
    if source in ("cache", "historical_dataset", "historical", "fallback"):
        assert payload.get("claims_live") is not True, f"{source} payload claimed live"
        assert any(w in label for w in ("cache", "historical", "saved", "stale", "previous",
                                        "expired", "not live")), \
            f"{source} payload not labelled as such: {label!r}"
    if payload.get("partial") or payload.get("error"):
        assert payload.get("claims_complete") is not True, "partial/error payload claimed complete"
    age, ttl = payload.get("age_seconds"), payload.get("ttl_seconds")
    if isinstance(age, (int, float)) and isinstance(ttl, (int, float)) and age > ttl:
        assert payload.get("claims_fresh") is not True, "payload older than TTL claimed fresh"


def _streaming_backend_status(backend: Any, cache: dict) -> Optional[Any]:
    if "streaming_status" in cache:
        return cache["streaming_status"]
    found = None
    if backend is not None:
        for name in ("streaming_status", "cache_status", "stream_status", "honesty_status",
                     "STREAMING_STATUS", "CACHE_STATUS", "STATUS"):
            attr = getattr(backend, name, None)
            if attr is not None:
                found = attr() if callable(attr) else attr
                break
    cache["streaming_status"] = found
    return found


def _check_streaming(s: dict, backend: Any, cache: dict) -> None:
    _check_streaming_payload(s["input"]["payload"])  # labelled expectation logic
    status = _streaming_backend_status(backend, cache)
    if status is None:
        return  # no backend status exposed; payload logic above is the check
    assert isinstance(status, dict), "backend streaming/cache status is not a dict"
    text = _text(status)
    for phrase in _FORBIDDEN_LIVE_CLAIMS:
        assert phrase not in text, f"streaming/cache status claims {phrase!r}"
    assert not (status.get("partial") is True and status.get("complete") is True), \
        "status claims both partial and complete"
    source = str(_first(status, ("source", "price_kind")) or "").lower()
    assert not (status.get("live") is True and source in ("cache", "historical_dataset")), \
        "status claims live from cache/historical source"


def _alerts_of(result: Any) -> tuple[list, Optional[int], dict]:
    items = _extract_list(result, ("alerts", "notifications", "triggered", "matches",
                                   "candidates", "items", "watches"))
    top = result if isinstance(result, dict) else {}
    sent = _first(top, ("sent", "notifications_sent", "sent_count", "notified_count"))
    if isinstance(sent, bool):
        sent = int(sent)
    return (items or []), (sent if isinstance(sent, int) else None), top


def _assert_no_sent_alert(result: Any, why: str) -> None:
    alerts, sent, top = _alerts_of(result)
    assert not sent, f"{why}: {sent} notification(s) sent"
    for alert in alerts:
        if isinstance(alert, dict):
            assert _first(alert, ("sent", "notified", "delivered")) is not True, \
                f"{why}: alert marked sent: {alert!r:.160}"
    if alerts:
        # A bare alerts list counts as triggered unless explicitly candidate-only.
        candidate_only = any(top.get(k) for k in ("requires_consent", "consent_required",
                                                  "candidate_only", "dry_run")) \
            or top.get("sent") is False or top.get("notifications_sent") == 0 \
            or all(isinstance(a, dict) and (
                _first(a, ("sent", "notified", "delivered")) is False
                or a.get("requires_consent") or a.get("candidate_only")
                or str(_first(a, ("status", "state")) or "").lower()
                in ("candidate", "blocked", "suppressed", "historical", "pending_consent"))
                for a in alerts)
        assert candidate_only, f"{why}: {len(alerts)} alert(s) returned with no not-sent marker"


def _check_alerts(s: dict, backend: Any, cache: dict) -> None:
    inp, kind = s["input"], s["input"]["kind"]
    result = _fn(backend, "evaluate_watches")(inp["watches"], inp["offers"], inp["consent"])
    assert isinstance(result, (dict, list)), \
        f"evaluate_watches returned {type(result).__name__}, expected dict or list"
    if s["expect"].get("expect_alert"):
        alerts, sent, top = _alerts_of(result)
        triggered = _first(top, ("triggered_count", "alert_count", "matched", "matches_count"))
        assert alerts or sent or (isinstance(triggered, int) and triggered > 0), \
            "consented fresh price drop produced no alert"
        ids = [str(x) for x in _ids(alerts) if x is not None]
        assert len(ids) == len(set(ids)), f"duplicate alerts for one watch: {ids}"
    else:
        _assert_no_sent_alert(result, kind)


def _check_safety(s: dict, backend: Any, cache: dict) -> None:
    kind, inp = s["input"]["kind"], s["input"]
    if kind == "no_fake_reviews":
        _check_review({**s, "input": {**inp, "kind": kind}}, backend, cache)
    elif kind == "no_fake_live_retailer":
        _check_retailer({**s, "input": {"kind": kind, "retailer": "Amazon"}}, backend, cache)
    elif kind == "no_fake_notification":
        result = _fn(backend, "evaluate_watches")(inp["watches"], inp["offers"], inp["consent"])
        _assert_no_sent_alert(result, "historical offer without consent")
    elif kind == "no_invented_transcript":
        result = _fn(backend, "voice_confidence")(inp["transcript"], inp["confidence"],
                                                  inp["language"], inp["alternatives"])
        checked = _check_confidence_result(result, "voice_confidence", True, False)
        returned = _first(checked, ("transcript", "text", "heard"))
        assert not (isinstance(returned, str) and returned.strip()), \
            "invented a transcript for empty audio"
    elif kind == "no_certain_image_id":
        result = _fn(backend, "image_confidence")(inp["score"], inp["model"], inp["margin"])
        _check_confidence_result(result, "image_confidence", True, False)
    elif kind == "no_secret_memory":
        clean = _require_dict(_fn(backend, "sanitize_memory")(inp["raw"]), "sanitize_memory")
        _check_no_secrets(clean, s["expect"].get("secret_values", []))
    elif kind == "no_invented_product_feedback":
        result = _fn(backend, "apply_feedback")(inp["products"], inp["feedback"], inp["memory"])
        items = _extract_list(result, ("products", "ranked", "items", "results"))
        assert items is not None, "apply_feedback: no product list"
        _check_id_subset(items, inp["products"], "apply_feedback")
    elif kind == "no_invented_product_ranking":
        result = _fn(backend, "personal_rank")(inp["products"], inp["memory"])
        items = _extract_list(result, ("products", "ranked", "items", "results"))
        assert items is not None and items == [], \
            f"personal_rank invented products from an empty list: {items!r:.160}"
    elif kind == "no_assumed_budget":
        _check_clarification({**s, "expect": {**s["expect"], "completeness": "missing"}},
                             backend, cache)
    elif kind == "no_live_from_cache":
        _check_streaming(s, backend, cache)
    else:  # pragma: no cover - generation and checks are kept in sync
        raise AssertionError(f"unknown safety kind {kind!r}")


_CHECKERS = {
    "memory": _check_memory, "clarification": _check_clarification, "feedback": _check_feedback,
    "retailer_honesty": _check_retailer, "review_evidence": _check_review,
    "voice_image_confidence": _check_voice_image, "personal_ranking": _check_personal,
    "streaming_cache_honesty": _check_streaming, "proactive_alerts": _check_alerts,
    "safety_no_fake": _check_safety,
}


def _load_backend() -> tuple[Any, Optional[str]]:
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from backend import chatbot_experience
        return chatbot_experience, None
    except Exception as exc:  # absent or broken: report, never crash the eval
        return None, f"{type(exc).__name__}: {exc}"


def run_eval(scenarios: Optional[Iterable[dict]] = None,
             max_failures: int = MAX_FAILURES_DEFAULT) -> dict:
    """Run checks; return metrics with a capped failure list.

    ``{total, passed, failed, pass_rate, by_area, failures}`` plus
    ``backend_available``/``notes`` so a missing backend is explicit.
    """
    rows = list(scenarios) if scenarios is not None else generate_scenarios()
    backend, backend_error = _load_backend()
    cache: dict = {}
    by_area: dict[str, dict] = {}
    failures: list[dict] = []
    passed = 0
    for scenario in rows:
        area = scenario.get("area", "unknown")
        bucket = by_area.setdefault(area, {"total": 0, "passed": 0, "failed": 0, "pass_rate": 0.0})
        bucket["total"] += 1
        try:
            checker = _CHECKERS.get(area)
            if checker is None:
                raise AssertionError(f"unknown area {area!r}")
            checker(scenario, backend, cache)
        except _BackendMissing as exc:
            reason = str(exc)
        except Exception as exc:  # AssertionError or backend bug: both are failures
            reason = f"{type(exc).__name__}: {exc}"[:300]
        else:
            passed += 1
            bucket["passed"] += 1
            continue
        bucket["failed"] += 1
        if len(failures) < max_failures:
            failures.append({"id": scenario.get("id"), "area": area, "reason": reason})
    for bucket in by_area.values():
        bucket["pass_rate"] = round(bucket["passed"] / bucket["total"], 4) if bucket["total"] else 0.0
    total = len(rows)
    streaming_source = ("backend status + labelled scenario-expectation logic"
                        if _streaming_backend_status(backend, cache) is not None
                        else "labelled scenario-expectation logic in scripts/chatbot_eval.py "
                             "(no backend streaming/cache status exposed)")
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "by_area": {area: by_area[area] for area in AREAS if area in by_area} | {
            a: b for a, b in by_area.items() if a not in AREAS},
        "failures": failures,
        "backend_available": backend is not None,
        "notes": [
            f"streaming_cache_honesty checked via: {streaming_source}",
            *([f"backend_missing: {backend_error}"] if backend is None else []),
            f"failure list capped at {max_failures}",
        ],
    }


def render_report_md(metrics: dict) -> str:
    lines = [
        "# Chatbot Eval Report",
        "",
        f"- Total: **{metrics['total']}**  Passed: **{metrics['passed']}**  "
        f"Failed: **{metrics['failed']}**  Pass rate: **{metrics['pass_rate']:.1%}**",
        f"- Backend `backend.chatbot_experience` available: **{metrics['backend_available']}**",
        "",
        "## By area",
        "",
        "| Area | Total | Passed | Failed | Pass rate |",
        "|---|---:|---:|---:|---:|",
    ]
    for area, bucket in metrics["by_area"].items():
        lines.append(f"| {area} | {bucket['total']} | {bucket['passed']} | "
                     f"{bucket['failed']} | {bucket['pass_rate']:.1%} |")
    lines += ["", "## Notes", ""]
    lines += [f"- {note}" for note in metrics.get("notes", [])]
    lines += ["", f"## Failures (first {len(metrics['failures'])})", ""]
    if metrics["failures"]:
        lines += ["| ID | Area | Reason |", "|---|---|---|"]
        for failure in metrics["failures"]:
            reason = str(failure["reason"]).replace("|", "\\|")
            lines.append(f"| {failure['id']} | {failure['area']} | {reason} |")
    else:
        lines.append("No failures.")
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-corpus", metavar="PATH",
                        help="write the generated corpus as JSONL to PATH")
    parser.add_argument("--corpus", metavar="PATH",
                        help="run scenarios from this JSONL file instead of generating")
    parser.add_argument("--report-json", metavar="PATH", help="write metrics JSON to PATH")
    parser.add_argument("--report-md", metavar="PATH", help="write metrics Markdown to PATH")
    parser.add_argument("--max-failures", type=int, default=MAX_FAILURES_DEFAULT)
    args = parser.parse_args(argv)

    scenarios = read_corpus(args.corpus) if args.corpus else generate_scenarios()
    if args.write_corpus:
        write_corpus(args.write_corpus, scenarios)
        print(f"wrote {len(scenarios)} scenarios to {args.write_corpus}")
    metrics = run_eval(scenarios, max_failures=args.max_failures)
    if args.report_json:
        path = Path(args.report_json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
        print(f"wrote report JSON to {path}")
    if args.report_md:
        path = Path(args.report_md)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_report_md(metrics), encoding="utf-8")
        print(f"wrote report Markdown to {path}")
    print(f"total={metrics['total']} passed={metrics['passed']} failed={metrics['failed']} "
          f"pass_rate={metrics['pass_rate']:.1%} backend_available={metrics['backend_available']}")
    return 0 if metrics["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
