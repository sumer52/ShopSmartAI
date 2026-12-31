"""Chatbot best-experience layer (2026-12-31).

Pure, deterministic helpers shared by the chat endpoint and the
``/api/experience/*`` routes. Honesty contract, inherited from the rest of
ShopSmart and never weakened here:

* No retailer is integrated. Blocked adapters stay blocked; nothing in this
  module fabricates a live price, stock state, review, or notification.
* Cross-session memory, personal ranking and proactive alerts are opt-in.
  Without explicit consent they are inert (empty / unchanged / no alerts).
* Review intelligence reports *insufficient evidence* instead of a summary
  when the permitted review sample is too small to support one.
* Voice/image confidence is a band with a confirmation step, never an
  exact-match or exact-transcript claim.
* Streaming is status-first; answer text is rendered only after catalog
  grounding, so token streaming is reported honestly as unavailable.
"""
import copy
import re
import time

from backend.product_title import parse_product_title as _parse_title

# --------------------------------------------------------------------------
# 1. Cross-session memory (budget / brand / size / use-case), consent-gated
# --------------------------------------------------------------------------

MEMORY_FIELDS = ("budget", "brand", "size", "use_case", "priorities",
                 "excluded_brands")
_MAX_TEXT = 80
_MAX_LIST = 12


def _clean_text(value, limit=_MAX_TEXT):
    if not isinstance(value, str):
        return None
    text = re.sub(r"\s+", " ", value).strip()[:limit]
    return text or None


def _clean_list(value):
    if isinstance(value, str):
        value = [part for part in re.split(r"[,;]", value)]
    if not isinstance(value, (list, tuple)):
        return []
    out = []
    for item in value:
        text = _clean_text(item, 60)
        if text and text.casefold() not in {x.casefold() for x in out}:
            out.append(text)
        if len(out) >= _MAX_LIST:
            break
    return out


def _clean_budget(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    if not 1 <= number <= 10_000_000:
        return None
    return int(number) if number == int(number) else round(number, 2)


def sanitize_memory(raw):
    """Normalize a memory/profile dict from guest local storage or the
    signed-in workspace payload. Unknown keys are dropped; values are
    bounded. Consent flags default to False (opt-in only)."""
    raw = raw if isinstance(raw, dict) else {}
    # Accept both the profile shape (budget/brand/use_case) and the nested
    # experience shape (memory: {...}).
    src = raw.get("memory") if isinstance(raw.get("memory"), dict) else raw
    feedback = src.get("feedback") if isinstance(src.get("feedback"), dict) else {}
    memory = {
        "consent": src.get("consent") is True,
        "personal_ranking": src.get("personal_ranking") is True
        or src.get("personalRanking") is True,
        "alerts_consent": src.get("alerts_consent") is True
        or src.get("alertsConsent") is True,
        "budget": _clean_budget(src.get("budget")),
        "brand": _clean_text(src.get("brand")),
        "brands": _clean_list(src.get("brands")),
        "size": _clean_text(src.get("size"), 24),
        "use_case": _clean_text(src.get("use_case") or src.get("useCase")),
        "priorities": _clean_list(src.get("priorities")),
        "excluded_brands": _clean_list(
            src.get("excluded_brands") or src.get("excludedBrands")),
        "feedback": {
            "liked_brands": _clean_list(feedback.get("liked_brands")
                                        or feedback.get("likedBrands")),
            "disliked_brands": _clean_list(feedback.get("disliked_brands")
                                           or feedback.get("dislikedBrands")),
            "max_price_hint": _clean_budget(feedback.get("max_price_hint")
                                            or feedback.get("maxPriceHint")),
            "disliked_product_ids": _clean_list(
                feedback.get("disliked_product_ids")
                or feedback.get("dislikedProductIds"))[:50],
            "liked_product_ids": _clean_list(
                feedback.get("liked_product_ids")
                or feedback.get("likedProductIds"))[:50],
        },
    }
    if memory["brand"] and memory["brand"] not in memory["brands"]:
        memory["brands"] = [memory["brand"], *memory["brands"]][:_MAX_LIST]
    excluded = {b.casefold() for b in memory["excluded_brands"]}
    memory["brands"] = [b for b in memory["brands"]
                        if b.casefold() not in excluded]
    if memory["brand"] and memory["brand"].casefold() in excluded:
        memory["brand"] = None
    return memory


def memory_for_chat(raw):
    """Memory that may influence a new chat. Empty without consent."""
    memory = sanitize_memory(raw)
    if not memory["consent"]:
        return {}
    return {k: v for k, v in memory.items()
            if k not in ("consent",) and v not in (None, [], {}, False)}


def memory_summary(raw):
    """Visible, editable rows for the memory panel (one per known field)."""
    memory = sanitize_memory(raw)
    rows = []
    labels = {"budget": "Budget", "brand": "Preferred brand",
              "size": "Size", "use_case": "Main use",
              "priorities": "Priorities", "excluded_brands": "Avoid brands"}
    values = {
        "budget": (f"₹{memory['budget']:,.0f}" if memory["budget"] else None),
        "brand": memory["brand"],
        "size": memory["size"],
        "use_case": memory["use_case"],
        "priorities": ", ".join(memory["priorities"]) or None,
        "excluded_brands": ", ".join(memory["excluded_brands"]) or None,
    }
    for field in MEMORY_FIELDS:
        if values[field]:
            rows.append({"field": field, "label": labels[field],
                         "value": values[field], "editable": True,
                         "deletable": True})
    return {"consent": memory["consent"],
            "personal_ranking": memory["personal_ranking"],
            "alerts_consent": memory["alerts_consent"],
            "rows": rows,
            "storage": "guest: this device only; signed-in: private cloud "
                       "workspace (existing /api/workspace)",
            "note": ("Remembered across chats because you opted in. Edit or "
                     "delete any row; turning consent off stops reuse."
                     if memory["consent"] else
                     "Not remembered across chats. Opt in to reuse budget, "
                     "brand, size and use-case in new chats.")}


def delete_memory_field(raw, field):
    memory = sanitize_memory(raw)
    if field in ("budget", "brand", "size", "use_case"):
        memory[field] = None
        if field == "brand":
            memory["brands"] = []
    elif field in ("priorities", "excluded_brands", "brands"):
        memory[field] = []
    elif field == "feedback":
        memory["feedback"] = sanitize_memory({})["feedback"]
    elif field == "all":
        return sanitize_memory({})
    return memory


def merge_memory(existing, updates):
    """Apply an explicit edit. Consent in ``updates`` wins; turning consent
    off also disables personal ranking and alerts (they depend on it)."""
    memory = sanitize_memory(existing)
    updates = updates if isinstance(updates, dict) else {}
    candidate = dict(memory)
    for key, value in updates.items():
        if key in memory:
            candidate[key] = value
    merged = sanitize_memory(candidate)
    if not merged["consent"]:
        merged["personal_ranking"] = False
        merged["alerts_consent"] = False
    return merged


# --------------------------------------------------------------------------
# 2. Clarification: one highest-value question, never repeat known/asked
# --------------------------------------------------------------------------

_SIZE_CATEGORIES = {"clothing", "footwear", "fashion accessories", "watches"}
_USE_CASE_CATEGORIES = {"laptops", "smartphones", "tablets", "headphones",
                        "televisions", "cameras", "footwear", "clothing",
                        "smartwatches", "appliances", "furniture"}

_CLARIFICATIONS = {
    "category": (100, "What product are you looking for?",
                 ["Smartphone", "Laptop", "Headphones", "Shoes"]),
    "budget": (90, "What is your maximum budget?",
               ["Under ₹2,000", "Under ₹10,000", "Under ₹25,000",
                "No budget limit"]),
    "size": (80, "What size should I look for?",
             ["S", "M", "L", "XL", "UK 8", "UK 9", "UK 10"]),
    "use_case": (70, "What will you mainly use it for?",
                 ["Coding", "Gaming", "Photography", "Office", "Running",
                  "Everyday use"]),
    "brand": (40, "Any preferred brand, or should I show all brands?",
              ["Show all brands"]),
}


def _known_fields(state):
    known = set()
    criteria = state.get("criteria") if isinstance(state.get("criteria"), dict) else {}
    if state.get("category") or criteria.get("category"):
        known.add("category")
    if (state.get("budget_max") is not None or state.get("budget_min") is not None
            or state.get("budget") is not None or state.get("budget_answered")
            or criteria.get("max_price") is not None
            or criteria.get("min_price") is not None):
        known.add("budget")
    if (state.get("brand") or state.get("brands") or state.get("preferred_brands")
            or state.get("excluded_brands") or criteria.get("brand")
            or criteria.get("brands") or criteria.get("exclude_brands")):
        known.add("brand")
    attrs = criteria.get("attributes") if isinstance(criteria.get("attributes"), dict) else {}
    if state.get("size") or attrs.get("size"):
        known.add("size")
    if state.get("use_case") or state.get("usage") or state.get("priorities"):
        known.add("use_case")
    for field in state.get("known_fields") or []:
        if isinstance(field, str):
            known.add(field)
    return known


def next_clarification(state):
    """Exactly one question: the unknown, unasked field with the highest
    decision value for this category. ``None`` when nothing material is
    left to ask. Known and previously asked fields are never repeated."""
    state = state if isinstance(state, dict) else {}
    known = _known_fields(state)
    asked = {str(q) for q in (state.get("asked_questions") or [])}
    category = str(state.get("category")
                   or (state.get("criteria") or {}).get("category") or "")
    candidates = []
    for field, (score, question, options) in _CLARIFICATIONS.items():
        if field in known or field in asked:
            continue
        if field == "size" and category.casefold() not in _SIZE_CATEGORIES:
            continue
        if field == "use_case" and category \
                and category.casefold() not in _USE_CASE_CATEGORIES:
            continue
        if field != "category" and "category" not in known:
            continue  # category first; other questions need its context
        candidates.append((score, field, question, options))
    if not candidates:
        return None
    score, field, question, options = max(candidates)
    if field == "budget" and category:
        question = f"What is your maximum budget for {category}?"
    return {"field": field, "question": question, "options": list(options),
            "value_score": score,
            "reason": f"{field} is unknown and changes the shortlist most; "
                      "known and already-asked fields are not repeated."}


# --------------------------------------------------------------------------
# 3 + 7. Feedback reranking and opt-in explainable personal ranking
# --------------------------------------------------------------------------

WHY_NOT_REASONS = (
    {"id": "too_expensive", "label": "Too expensive"},
    {"id": "wrong_brand", "label": "Wrong brand"},
    {"id": "missing_feature", "label": "Missing a feature"},
    {"id": "poor_reviews", "label": "Reviews look weak"},
    {"id": "wrong_size", "label": "Wrong size"},
    {"id": "style", "label": "Not my style"},
    {"id": "already_own", "label": "I already own this"},
    {"id": "other", "label": "Other"},
)
_WHY_NOT_IDS = {r["id"] for r in WHY_NOT_REASONS}


def _price(product):
    try:
        value = float(product.get("price"))
    except (TypeError, ValueError, AttributeError):
        return None
    return value if value == value and value >= 0 else None


def _brand(product):
    return str(product.get("brand") or "").strip()


def apply_feedback(products, feedback, memory=None):
    """Instant rerank from a thumbs up/down (+ why-not reason).

    Deterministic and bounded: the target moves, same-brand / over-price
    items move less, everything else keeps relative order. Preference
    learning is written into the returned memory only with consent;
    otherwise it is reported as session-only learning."""
    items = [copy.deepcopy(p) for p in (products or []) if isinstance(p, dict)]
    feedback = feedback if isinstance(feedback, dict) else {}
    vote = str(feedback.get("vote") or "").casefold()
    if vote in ("up", "thumbs_up", "like", "positive"):
        vote = "up"
    elif vote in ("down", "thumbs_down", "dislike", "negative"):
        vote = "down"
    else:
        vote = None
    why = feedback.get("why_not") or feedback.get("whyNot")
    why = why if why in _WHY_NOT_IDS else None
    target_id = feedback.get("product_id") or feedback.get("productId")
    target = next((p for p in items if str(p.get("id")) == str(target_id)), None)
    mem = sanitize_memory(memory)
    learned = {"liked_brands": [], "disliked_brands": [],
               "max_price_hint": None, "disliked_product_ids": [],
               "liked_product_ids": []}
    if not vote or target is None:
        return {"products": items, "changed": False, "learned": learned,
                "memory": mem, "persisted": False,
                "explanation": "No usable feedback; order unchanged.",
                "why_not_reasons": list(WHY_NOT_REASONS)}
    target_brand = _brand(target).casefold()
    target_price = _price(target)
    scored = []
    for index, product in enumerate(items):
        delta, reasons = 0.0, []
        is_target = str(product.get("id")) == str(target_id)
        same_brand = bool(target_brand) and _brand(product).casefold() == target_brand
        price = _price(product)
        if vote == "up":
            if is_target:
                delta += 100; reasons.append("You liked this")
            elif same_brand:
                delta += 15; reasons.append(f"Same brand you liked ({_brand(target)})")
        else:
            if is_target:
                delta -= 100; reasons.append("You said this is not for you")
            elif why == "wrong_brand" and same_brand:
                delta -= 40; reasons.append(f"Same brand you rejected ({_brand(target)})")
            elif why == "too_expensive" and price is not None \
                    and target_price is not None and price >= target_price:
                delta -= 30; reasons.append("Priced at or above the one you called too expensive")
            elif why == "poor_reviews":
                rating = product.get("rating")
                if isinstance(rating, (int, float)) and rating < 3.5:
                    delta -= 20; reasons.append("Recorded rating below 3.5")
            elif why == "wrong_size":
                size = str((product.get("specs") or {}).get("size")
                           or product.get("size") or "")
                target_size = str((target.get("specs") or {}).get("size")
                                  or target.get("size") or "")
                if size and target_size and size.casefold() == target_size.casefold():
                    delta -= 25; reasons.append(f"Same size you rejected ({target_size})")
        if reasons:
            product["feedback_rank_reason"] = "; ".join(reasons)
        scored.append((index - delta / 10.0, index, product))
    # Stable sort by adjusted position: liked items rise, rejected items
    # sink, untouched items keep their relative order.
    reranked = [p for _, _, p in sorted(scored, key=lambda x: (x[0], x[1]))]
    changed = [str(p.get("id")) for p in reranked] != [str(p.get("id")) for p in items]
    if vote == "up":
        learned["liked_product_ids"] = [str(target_id)]
        if _brand(target):
            learned["liked_brands"] = [_brand(target)]
    else:
        learned["disliked_product_ids"] = [str(target_id)]
        if why == "wrong_brand" and _brand(target):
            learned["disliked_brands"] = [_brand(target)]
        if why == "too_expensive" and target_price:
            learned["max_price_hint"] = _clean_budget(target_price)
    persisted = bool(mem["consent"])
    if persisted:
        fb = mem["feedback"]
        for key in ("liked_brands", "disliked_brands",
                    "liked_product_ids", "disliked_product_ids"):
            fb[key] = _clean_list([*fb[key], *learned[key]])[:50]
        if learned["max_price_hint"]:
            fb["max_price_hint"] = learned["max_price_hint"]
        if learned["disliked_brands"]:
            mem["excluded_brands"] = _clean_list(
                [*mem["excluded_brands"], *learned["disliked_brands"]])
    label = next((r["label"] for r in WHY_NOT_REASONS if r["id"] == why), None)
    explanation = ("Moved this up and similar-brand items with it."
                   if vote == "up" else
                   "Moved this down" + (f" ({label.lower()})" if label else "")
                   + " and reranked the rest instantly.")
    explanation += (" Preference saved to your consented memory."
                    if persisted else
                    " Applied to this session only — memory consent is off.")
    return {"products": reranked, "changed": changed, "learned": learned,
            "memory": mem, "persisted": persisted,
            "explanation": explanation,
            "why_not_reasons": list(WHY_NOT_REASONS)}


_PERSONAL_BOOST_CAP = 30.0


def personal_rank(products, memory):
    """Opt-in personal ranking. Off (no consent / toggle off) returns the
    input order untouched. On: bounded boosts with a reason per product;
    mandatory filters have already run upstream and are never overridden."""
    items = [copy.deepcopy(p) for p in (products or []) if isinstance(p, dict)]
    mem = sanitize_memory(memory)
    enabled = bool(mem["consent"] and mem["personal_ranking"])
    if not enabled:
        return {"products": items, "enabled": False, "changed": False,
                "explanation": "Personal ranking is off. Order is the "
                               "catalog ranking only; opt in under "
                               "Preferences to personalize it."}
    brands = {b.casefold() for b in mem["brands"]}
    liked = {b.casefold() for b in mem["feedback"]["liked_brands"]}
    disliked_ids = set(mem["feedback"]["disliked_product_ids"])
    scored = []
    for index, product in enumerate(items):
        boost, reasons = 0.0, []
        brand = _brand(product).casefold()
        price = _price(product)
        if brand and brand in brands:
            boost += 12; reasons.append(f"Preferred brand ({_brand(product)})")
        if brand and brand in liked:
            boost += 8; reasons.append("Brand you liked before")
        if mem["budget"] and price is not None and price <= mem["budget"]:
            boost += 6; reasons.append("Within your remembered budget")
        size = str((product.get("specs") or {}).get("size")
                   or product.get("size") or "")
        if mem["size"] and size and size.casefold() == str(mem["size"]).casefold():
            boost += 8; reasons.append(f"Your remembered size ({mem['size']})")
        text = " ".join(str(product.get(k) or "") for k in
                        ("name", "category", "product_type", "reason")).casefold()
        for term in [mem["use_case"], *mem["priorities"]]:
            if term and str(term).casefold() in text:
                boost += 4; reasons.append(f"Matches “{term}”")
                break
        if str(product.get("id")) in disliked_ids:
            boost -= 20; reasons.append("You rejected this before")
        boost = max(-_PERSONAL_BOOST_CAP, min(_PERSONAL_BOOST_CAP, boost))
        product["personal_boost"] = boost
        product["personal_rank_reasons"] = reasons
        scored.append((index - boost / 5.0, index, product))
    reranked = [p for _, _, p in sorted(scored, key=lambda x: (x[0], x[1]))]
    changed = [str(p.get("id")) for p in reranked] != [str(p.get("id")) for p in items]
    return {"products": reranked, "enabled": True, "changed": changed,
            "explanation": "Personal ranking on (your opt-in): preferred "
                           "brand, budget, size, use-case and past feedback "
                           "nudge order within a capped boost. Each card "
                           "shows its reasons; turn it off anytime."}


# --------------------------------------------------------------------------
# 4. Retailer adapter honest blocked status (UI payload)
# --------------------------------------------------------------------------

def retailer_ui_status():
    """UI-ready retailer rows. Every named retailer is blocked by
    authorization today; the historical catalog is the only active source
    and is explicitly not a retailer / not live."""
    from backend.retailers import retailer_status
    rows = []
    for row in retailer_status(include_historical=True):
        blocked = row["status"] != "ok" and not row["enabled"]
        rows.append({
            "name": row["name"],
            "status": row["status"],
            "enabled": bool(row["enabled"]),
            "is_retailer": bool(row["is_retailer"]),
            "freshness": row["freshness"],
            "ui_label": ("Historical catalog (recorded prices, not live)"
                         if not row["is_retailer"] else
                         "Not connected — no authorized feed"),
            "ui_detail": row["reason"],
            "live_prices": False,
            "live_stock": False,
            "blocked": blocked,
        })
    return {"retailers": rows,
            "active_sources": [r["name"] for r in rows if r["enabled"]],
            "blocked_retailers": [r["name"] for r in rows
                                  if r["is_retailer"] and r["blocked"]],
            "note": "No retailer prices or stock are fetched, scraped or "
                    "simulated. Catalog prices are historical snapshots."}


# --------------------------------------------------------------------------
# 5. Review intelligence: insufficient-evidence gate
# --------------------------------------------------------------------------

MIN_REVIEWS_FOR_SUMMARY = 5
MIN_SOURCES_FOR_SUMMARY = 2


def review_evidence_status(analyzed_count=0, source_count=0, bundle_count=0):
    """Gate review summaries on evidence volume. Aggregate bundles alone
    never count as individual reviews."""
    try:
        analyzed = max(0, int(analyzed_count or 0))
    except (TypeError, ValueError):
        analyzed = 0
    try:
        sources = max(0, int(source_count or 0))
    except (TypeError, ValueError):
        sources = 0
    try:
        bundles = max(0, int(bundle_count or 0))
    except (TypeError, ValueError):
        bundles = 0
    if analyzed < MIN_REVIEWS_FOR_SUMMARY or sources < MIN_SOURCES_FOR_SUMMARY:
        return {"status": "insufficient_evidence",
                "label": "Insufficient review evidence",
                "analyzed_reviews": analyzed, "source_count": sources,
                "bundle_count": bundles, "summary_allowed": False,
                "message": (f"Only {analyzed} permitted individual "
                            f"review(s) from {sources} source(s) are "
                            "available; at least "
                            f"{MIN_REVIEWS_FOR_SUMMARY} reviews from "
                            f"{MIN_SOURCES_FOR_SUMMARY} sources are needed "
                            "before themes or sentiment are summarized. "
                            "Recorded rating/count are historical catalog "
                            "fields, not a review summary."),
                "limitations": "No authenticity verdict is made from a "
                               "small sample."}
    level = "limited" if analyzed < 20 else "available"
    return {"status": level,
            "label": ("Limited review evidence" if level == "limited"
                      else "Review evidence available"),
            "analyzed_reviews": analyzed, "source_count": sources,
            "bundle_count": bundles, "summary_allowed": True,
            "message": (f"{analyzed} permitted individual reviews from "
                        f"{sources} sources. Themes are cue counts, not "
                        "representative sentiment."),
            "limitations": "Heuristic cue analysis, not proof of "
                           "authenticity or of all-customer opinion."}


def annotate_review_payload(payload):
    """Add the evidence gate to an evidence.reviews() payload in place."""
    if not isinstance(payload, dict):
        return payload
    intelligence = payload.get("intelligence") or {}
    analyzed = payload.get("analyzed_review_count",
                           intelligence.get("analyzed_reviews", 0))
    sources = intelligence.get("source_count", 0)
    bundles = (payload.get("aggregate_review_evidence") or {}).get(
        "source_bundle_count", 0)
    gate = review_evidence_status(analyzed, sources, bundles)
    payload["evidence_gate"] = gate
    # Display contract: UIs must show the insufficient-evidence state and
    # suppress theme/sentiment presentation when the gate fails. The raw
    # extractive fields stay for API compatibility and audit.
    payload["display_status"] = (payload.get("status")
                                 if gate["summary_allowed"]
                                 else "insufficient_evidence")
    return payload


# --------------------------------------------------------------------------
# 6. Voice / image confidence (Hindi, Telugu, Hinglish aware)
# --------------------------------------------------------------------------

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_TELUGU = re.compile(r"[\u0C00-\u0C7F]")
_HINGLISH_WORDS = {"kya", "hai", "mujhe", "chahiye", "wala", "wali", "under",
                   "mein", "ke", "liye", "acha", "achha", "bhai", "rupees",
                   "hazaar", "lakh", "sasta", "mehenga", "dikhao", "batao"}
_TELUGU_ROMAN = {"naaku", "kavali", "cheppu", "chupinchu", "entha", "ila",
                 "adi", "idi", "manchi", "takkuva", "ekkuva", "rupayalu"}


def detect_script_language(text):
    text = str(text or "")
    if _TELUGU.search(text):
        return "te"
    if _DEVANAGARI.search(text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.casefold()))
    if words & _TELUGU_ROMAN:
        return "te-roman"
    if len(words & _HINGLISH_WORDS) >= 2:
        return "hinglish"
    return "en"


def voice_confidence(transcript, confidence=None, language="auto",
                     alternatives=None):
    """Confidence band + confirmation guidance for a transcript.

    Browser/server recognizers often omit confidence; that is reported as
    ``unknown``, never invented. Confirmation is always required before
    sending, and numbers/brands are called out at lower confidence."""
    text = str(transcript or "").strip()
    detected = detect_script_language(text)
    try:
        conf = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        conf = None
    if conf is not None and not 0 <= conf <= 1:
        conf = None
    if conf is None:
        band = "unknown"
    elif conf >= 0.85:
        band = "high"
    elif conf >= 0.6:
        band = "medium"
    else:
        band = "low"
    warnings = []
    if not text:
        warnings.append("No speech was recognized. Type your query or retry.")
    if band in ("low", "unknown") and re.search(r"\d", text):
        warnings.append("Check numbers (budget/size) carefully — speech "
                        "recognition often mishears them.")
    if band == "low":
        warnings.append("Low recognition confidence: edit the text before "
                        "sending, or type instead.")
    requested = str(language or "auto").casefold()
    mismatch = (requested in ("hi", "te", "en")
                and detected not in (requested, "hinglish", "te-roman")
                and detected != "en")
    if mismatch:
        warnings.append(f"Transcript looks like {detected}, not the "
                        f"selected {requested}. Check the language setting.")
    alts = [str(a)[:200] for a in (alternatives or []) if str(a).strip()][:3]
    return {"transcript": text[:2000], "confidence": conf, "band": band,
            "detected_language": detected,
            "suggested_language": ("hi" if detected == "hinglish" else
                                   "te" if detected == "te-roman" else detected),
            "confirmation_required": True,
            "auto_send": False,
            "alternatives": alts,
            "warnings": warnings,
            "label": {"high": "Heard clearly — please confirm",
                      "medium": "Heard with some uncertainty — please check",
                      "low": "Uncertain transcription — please edit",
                      "unknown": "Transcription confidence not reported — "
                                 "please check"}[band]}


def image_confidence(score, model="legacy", margin=None):
    """Band a visual-similarity score. Similarity is resemblance, never
    exact product/variant identification."""
    try:
        value = float(score)
    except (TypeError, ValueError):
        value = None
    if value is None or value != value:
        return {"score": None, "band": "unknown", "exact_match_claimed": False,
                "label": "Visual match confidence unavailable",
                "message": "Describe the item to search by text instead."}
    value = max(0.0, min(1.0, value))
    clip = "clip" in str(model or "").casefold()
    high, medium = (0.85, 0.70) if clip else (0.90, 0.78)
    band = "high" if value >= high else "medium" if value >= medium else "low"
    close = False
    try:
        close = margin is not None and float(margin) < 0.03
    except (TypeError, ValueError):
        close = False
    if close and band == "high":
        band = "medium"
    return {"score": round(value, 3), "band": band,
            "model": str(model or "legacy"),
            "exact_match_claimed": False,
            "close_alternatives": close,
            "label": {"high": "Strong visual resemblance",
                      "medium": "Possible visual resemblance",
                      "low": "Weak visual resemblance"}[band],
            "message": "Resemblance only — this does not confirm the exact "
                       "product, variant, price or stock. Check the card "
                       "details before deciding."}


# --------------------------------------------------------------------------
# 9. Speed: streaming status + instant cache honesty
# --------------------------------------------------------------------------

STREAMING_STATUS = {
    "status_streaming": True,
    "token_streaming": False,
    "first_event": "status (sent before catalog work starts)",
    "answer_delivery": "single grounded final event",
    "reason": "Answer text is rendered server-side from validated catalog "
              "records; streaming ungrounded tokens could state prices or "
              "products that fail the guardrail, so tokens are not streamed.",
    "cache": "categories/config/status are briefly cacheable; chat, "
             "workspace and prices are never cached (no-store).",
}

_STATUS_CACHE = {}
_STATUS_CACHE_TTL = 60.0


def cached_status(key, builder, ttl=_STATUS_CACHE_TTL, now=None):
    """Tiny TTL cache for deterministic status payloads only (never chat,
    prices, or per-user data). Returns (payload, cache_hit)."""
    now = time.monotonic() if now is None else now
    entry = _STATUS_CACHE.get(key)
    if entry and now - entry[0] < ttl:
        return copy.deepcopy(entry[1]), True
    payload = builder()
    _STATUS_CACHE[key] = (now, copy.deepcopy(payload))
    return payload, False


def stream_status_events():
    """Ordered honest status labels for /api/chat/stream."""
    return ["Understanding your request…",
            "Checking the recorded catalog…",
            "Applying your filters and ranking matches…"]


# --------------------------------------------------------------------------
# 10. Proactive alerts: consent + local watch, no fake notifications
# --------------------------------------------------------------------------

def sanitize_watches(raw):
    watches = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        product_id = _clean_text(str(item.get("product_id") or ""), 120)
        if not product_id:
            continue
        kind = item.get("kind") if item.get("kind") in (
            "price_drop", "back_in_stock", "any") else "any"
        watches.append({
            "product_id": product_id,
            "name": _clean_text(item.get("display_title") or _parse_title(item.get("name"))["display_title"], 160),
            "kind": kind,
            "target_price": _clean_budget(item.get("target_price")),
            "baseline_price": _clean_budget(item.get("baseline_price")),
            "baseline_kind": "historical_snapshot",
            "active": not (item.get("active") is False
                           or item.get("enabled") is False
                           or item.get("paused") is True),
        })
        if len(watches) >= 50:
            break
    return watches


def evaluate_watches(watches, offers=None, consent=False):
    """Evaluate watches against *authorized live* offers only.

    Without consent, or without an authorized live offer for a product,
    the result is explicitly blocked/pending with zero alerts — a
    historical snapshot price can never trigger a price-drop or
    back-in-stock notification."""
    clean = sanitize_watches(watches)
    if not consent:
        return {"status": "consent_required", "alerts": [],
                "watches": clean,
                "message": "Alerts are off. Opt in to watch for price "
                           "drops or back-in-stock updates."}
    live = {}
    for offer in offers or []:
        if not isinstance(offer, dict):
            continue
        if offer.get("authorized") is not True or offer.get("live") is not True:
            continue  # historical / unauthorized data can never alert
        pid = str(offer.get("product_id") or "")
        if pid:
            live[pid] = offer
    alerts, pending = [], []
    for watch in clean:
        if not watch.get("active", True):
            pending.append({**watch, "status": "inactive"})
            continue
        offer = live.get(watch["product_id"])
        if not offer:
            pending.append({**watch, "status": "blocked_no_authorized_feed"})
            continue
        price = _price(offer)
        in_stock = offer.get("in_stock") is not False \
            and offer.get("available") is not False
        if watch["kind"] in ("price_drop", "any") and price is not None \
                and in_stock:
            target = watch["target_price"]
            baseline = watch["baseline_price"]
            if (target is not None and price <= target) or (
                    target is None and baseline is not None and price < baseline):
                alerts.append({"product_id": watch["product_id"],
                               "kind": "price_drop", "price": price,
                               "retailer": _clean_text(offer.get("retailer")),
                               "source": "authorized_live_offer"})
                continue
        if watch["kind"] in ("back_in_stock", "any") \
                and offer.get("in_stock") is True:
            alerts.append({"product_id": watch["product_id"],
                           "kind": "back_in_stock", "price": price,
                           "retailer": _clean_text(offer.get("retailer")),
                           "source": "authorized_live_offer"})
            continue
        pending.append({**watch, "status": "watching"})
    status = ("alerts_available" if alerts else
              "blocked_no_authorized_feed" if pending and not live else
              "watching")
    return {"status": status, "alerts": alerts, "pending": pending,
            "watches": clean,
            "message": ("Price/stock alerts need an authorized live retailer "
                        "feed, which is not connected yet. Your watchlist "
                        "is saved locally (or in your signed-in workspace) "
                        "and nothing will be sent until a real feed "
                        "confirms a change."
                        if status == "blocked_no_authorized_feed" else
                        "Watching with your consent; alerts only fire on "
                        "authorized live offers.")}


# --------------------------------------------------------------------------
# Combined status + chat enrichment
# --------------------------------------------------------------------------

def experience_status():
    retailers, cache_hit = cached_status("retailers", retailer_ui_status)
    return {"memory": {"fields": list(MEMORY_FIELDS), "consent_required": True,
                       "guest_storage": "local device storage",
                       "signed_in_storage": "existing private workspace API "
                                            "(/api/workspace profile)"},
            "clarification": {"one_question_at_a_time": True,
                              "never_repeats_known_or_asked": True},
            "feedback": {"why_not_reasons": list(WHY_NOT_REASONS),
                         "instant_rerank": True},
            "retailers": retailers,
            "review_intelligence": review_evidence_status(0, 0),
            "voice_image": {"confirmation_required": True,
                            "languages": ["en", "hi", "te", "hinglish"],
                            "exact_match_claimed": False},
            "personal_ranking": {"opt_in": True, "explainable": True,
                                 "boost_cap": _PERSONAL_BOOST_CAP},
            "streaming": dict(STREAMING_STATUS),
            "alerts": {"consent_required": True,
                       "status": "blocked_no_authorized_feed",
                       "fake_notifications": False},
            "cache_hit": cache_hit}


def enrich_chat_result(result, preferences=None):
    """Attach the experience block to a shopping_chat result (additive;
    existing keys untouched). Personal ranking reorders only with opt-in
    consent carried in preferences/profile memory."""
    if not isinstance(result, dict):
        return result
    prefs = result.get("preferences") if isinstance(
        result.get("preferences"), dict) else {}
    incoming = preferences if isinstance(preferences, dict) else {}
    memory_raw = incoming.get("memory") or incoming.get("profile") or prefs.get("memory")
    memory = sanitize_memory(memory_raw)
    products = result.get("products") or []
    personal = personal_rank(products, memory) if products else None
    if personal and personal["enabled"] and personal["changed"]:
        result["products"] = personal["products"]
    criteria = prefs.get("criteria") if isinstance(prefs.get("criteria"), dict) else {}
    state = {"category": criteria.get("category") or prefs.get("category"),
             "budget_max": criteria.get("max_price"),
             "budget_min": criteria.get("min_price"),
             "budget_answered": prefs.get("budget_confirmed"),
             "brand": criteria.get("brand") or prefs.get("brand"),
             "brands": criteria.get("brands"),
             "excluded_brands": criteria.get("exclude_brands"),
             "size": (criteria.get("attributes") or {}).get("size")
             if isinstance(criteria.get("attributes"), dict) else None,
             "use_case": prefs.get("use_case"),
             "priorities": prefs.get("priorities"),
             "asked_questions": prefs.get("asked_questions") or []}
    # The clarification already chosen for this turn (if any) is the one
    # question; only suggest a next one when products were shown and no
    # clarification is already on screen.
    clarification = None
    if products and not result.get("clarification"):
        clarification = next_clarification(state)
    result["experience"] = {
        "memory": memory_summary(memory),
        "next_clarification": clarification,
        "feedback": {"enabled": bool(products),
                     "why_not_reasons": list(WHY_NOT_REASONS)},
        "retailers": {"blocked": retailer_ui_status()["blocked_retailers"],
                      "active_sources": ["historical_catalog"],
                      "live_prices": False},
        "review_evidence": review_evidence_status(
            (result.get("review_insights") or {}).get(
                "analyzed_review_count", 0),
            ((result.get("review_insights") or {}).get("intelligence")
             or {}).get("source_count", 0)),
        "personal_ranking": ({"enabled": personal["enabled"],
                              "changed": personal["changed"],
                              "explanation": personal["explanation"]}
                             if personal else
                             {"enabled": False, "changed": False,
                              "explanation": "No products to rank."}),
        "streaming": dict(STREAMING_STATUS),
        "alerts": {"consent": memory["alerts_consent"],
                   "status": "blocked_no_authorized_feed"},
    }
    return result
