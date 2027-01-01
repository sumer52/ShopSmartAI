#!/usr/bin/env python3
"""Read-only 27-category audit for ShopSmart AI V4.

GET requests only. No writes, no auth, no POST (so /api/chat and
/api/recommendations are deliberately NOT exercised here).

Call budget (hard cap, default 60):
  1  GET /api/categories
  N  GET /api/products/search?category=<cat>&limit=10          (identity/specs/purity)
  N  GET /api/products/search?category=<cat>&max_price=<cap>   (price-filter boundary)
  5  global probes: q=laptop, q=iPhone 13,
     category=Smartphones&max_price=10000, max_price=abc (invalid),
     min_price>max_price (invalid)
With N=27 that is exactly 60. If the live category count differs, the
budget guard truncates later checks and marks them "untested" rather
than exceeding the cap. No retries: a failed call is recorded as-is.

Note on "top-5 purity": with no `q` and sort=recommended the backend
(master.paginated) returns cheapest-first, so the top-5 checked here is
the cheapest-5 identity check -- exactly where accessory/₹99-phone
pollution was verified on 2026-12-30.

Usage:
  python3 scripts/audit_27_categories.py [--base-url URL]
      [--max-calls 60] [--delay 0.4] [--timeout 25]
      [--out-json PATH] [--out-md PATH]
  python3 scripts/audit_27_categories.py --self-test   # offline, 0 calls
Subset re-runs (to stay inside a shared call budget):
  --only "Smartphones,Laptops" --skip-price-filter --skip-probes
  --probes-only --probe-set gaps
Transport: uses `requests` if installed (urllib truncated chunked
proxy responses with IncompleteRead on 2026-12-30), else urllib.
"""
import argparse, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import Counter

DEFAULT_BASE = "https://shopsmartai-v4-staging.onrender.com"

# Categories expected from backend/taxonomy.py DEPARTMENTS (23 + 4 update = 27).
EXPECTED_CATEGORIES = [
    "Appliances", "Automotive", "Baby Care", "Beauty & Personal Care",
    "Books & Stationery", "Cameras", "Clothing", "Computer Accessories",
    "Fashion Accessories", "Footwear", "Furniture", "Gaming", "Groceries",
    "Headphones", "Home & Kitchen", "Laptops", "Other Electronics",
    "Pet Supplies", "Services & Plans", "Smartphones", "Smartwatches",
    "Sports & Fitness", "Tablets", "Televisions", "Tools & Hardware",
    "Toys & Games", "Watches",
]

# Accessory identity words that must not headline a primary-device category.
ACCESSORY = re.compile(
    r"\b(case|cover|charger|charging cable|cable|strap|band for|screen guard|"
    r"tempered glass|protector|holder|stand|mount|sleeve|pouch|adapter|"
    r"power bank|stylus|mouse pad|stickers?|arm bag|remote control|"
    r"wall mount|replacement battery|earphone case)\b", re.I)
DEVICE_CATEGORIES = {"Smartphones", "Laptops", "Tablets", "Televisions",
                     "Cameras", "Smartwatches"}
# Conservative INR floors: below = implausible for a genuine primary product
# in that category (flagged for review, not asserted as definitely wrong).
PRICE_FLOOR = {"Smartphones": 1000, "Laptops": 5000, "Tablets": 2000,
               "Televisions": 3000, "Cameras": 1000, "Smartwatches": 300,
               "Headphones": 50, "Appliances": 200, "Furniture": 200,
               "Watches": 50, "Footwear": 50}
# Spec-value pollution patterns seen in the 2026-12-30 browser audit.
POLLUTED = [
    (re.compile(r"processor", re.I), re.compile(r"no wi-?fi|bluetooth", re.I)),
    (re.compile(r"operating_system|^os$", re.I), re.compile(r"bluetooth|wi-?fi \d", re.I)),
    (re.compile(r"battery", re.I), re.compile(r"inch|display", re.I)),
    (re.compile(r"model", re.I), re.compile(r"^iphone \d+$", re.I)),  # only flagged w/ accessory title
]
RAW_KEY = re.compile(r"^[a-z]+(_[a-z0-9]+)+$")  # snake_case leaking to UI


class Budget:
    def __init__(self, base, max_calls, delay, timeout):
        self.base, self.max_calls, self.delay, self.timeout = base.rstrip("/"), max_calls, delay, timeout
        self.calls = 0
        self.log = []

    def get(self, path, params=None):
        """One GET. Returns (status, parsed_json_or_None, error_or_None)."""
        if self.calls >= self.max_calls:
            return None, None, "budget_exhausted"
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        if self.calls:
            time.sleep(self.delay)
        self.calls += 1
        try:
            import requests  # optional; handles proxy/chunked bodies urllib truncates
        except ImportError:
            requests = None
        if requests is not None:
            try:
                r = requests.get(url, timeout=self.timeout,
                                 headers={"Accept": "application/json",
                                          "User-Agent": "shopsmart-audit-27/1.0"})
                self.log.append({"n": self.calls, "url": url, "status": r.status_code})
                try:
                    return r.status_code, r.json(), None
                except ValueError:
                    return r.status_code, None, "non_json_body"
            except Exception as e:
                self.log.append({"n": self.calls, "url": url, "status": None,
                                 "error": type(e).__name__})
                return None, None, type(e).__name__
        req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                    "Accept-Encoding": "identity",
                                                    "User-Agent": "shopsmart-audit-27/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                try:
                    body = r.read().decode("utf-8", "replace")
                except Exception as e:  # IncompleteRead: salvage partial body if usable
                    body = getattr(e, "partial", b"").decode("utf-8", "replace")
                    if not body:
                        raise
                self.log.append({"n": self.calls, "url": url, "status": r.status})
                try:
                    return r.status, json.loads(body), None
                except ValueError:
                    return r.status, None, "non_json_body"
        except urllib.error.HTTPError as e:
            self.log.append({"n": self.calls, "url": url, "status": e.code})
            try:
                return e.code, json.loads(e.read().decode("utf-8", "replace")), None
            except Exception:
                return e.code, None, "http_error_non_json"
        except Exception as e:  # timeout / DNS / connection: record, never retry
            self.log.append({"n": self.calls, "url": url, "status": None, "error": type(e).__name__})
            return None, None, type(e).__name__


def norm_title(name):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(name).casefold()).split())


def check_items(category, items):
    """Pure checks over one search page. Returns findings list of dicts."""
    f = []
    def add(sev, kind, detail):
        f.append({"severity": sev, "kind": kind, "detail": detail})
    if not items:
        add("P1", "empty_category", "category listed but search returned 0 items")
        return f
    top5 = items[:5]
    for i, p in enumerate(top5, 1):
        name, price = str(p.get("name", "")), p.get("price")
        if p.get("category") and p["category"] != category:
            add("P1", "category_mismatch",
                f"#{i} category={p['category']!r} in {category!r}: {name[:90]!r} price={price}")
        if category in DEVICE_CATEGORIES and ACCESSORY.search(name):
            add("P1", "accessory_in_device_top5",
                f"#{i} accessory-like title in {category}: {name[:90]!r} price={price}")
        floor = PRICE_FLOOR.get(category)
        if floor and isinstance(price, (int, float)) and 0 < price < floor:
            add("P1" if category in DEVICE_CATEGORIES else "P2", "implausible_price",
                f"#{i} price {price} < floor {floor} for {category}: {name[:90]!r}")
    for p in items:
        price = p.get("price")
        if not isinstance(price, (int, float)) or price <= 0 or price > 1e7:
            add("P2", "bad_price", f"price={price!r}: {str(p.get('name',''))[:90]!r}")
    titles = Counter(norm_title(p.get("name", "")) for p in items)
    for t, n in titles.items():
        if n > 1 and t:
            add("P2", "duplicate_title", f"{n}x identical normalized title in page: {t[:90]!r}")
    no_specs = sum(1 for p in items if not (p.get("specs") or p.get("attributes")))
    if no_specs:
        add("P2" if no_specs > len(items) / 2 else "P3", "missing_specs",
            f"{no_specs}/{len(items)} sampled items have empty specs+attributes")
    raw_keys, polluted = Counter(), []
    for p in items:
        specs = p.get("specs") or {}
        if isinstance(specs, dict):
            for k, v in specs.items():
                if RAW_KEY.match(str(k)):
                    raw_keys[str(k)] += 1
                for key_re, val_re in POLLUTED:
                    if key_re.search(str(k)) and val_re.search(str(v)):
                        if "model" in str(k).lower() and not ACCESSORY.search(str(p.get("name", ""))):
                            continue
                        polluted.append(f"{k}={v!r} on {str(p.get('name',''))[:70]!r}")
    if raw_keys:
        add("P3", "raw_spec_keys", f"snake_case spec keys in sample: {dict(raw_keys.most_common(6))}")
    for d in polluted[:5]:
        add("P2", "polluted_spec", d)
    return f


def severity_of(findings):
    for sev in ("P1", "P2", "P3"):
        if any(x["severity"] == sev for x in findings):
            return sev
    return "PASS(sample)"


def top5_summary(items):
    return [{"name": str(p.get("name", ""))[:120], "price": p.get("price"),
             "category": p.get("category"), "product_type": p.get("product_type"),
             "brand": p.get("brand")} for p in items[:5]]


def run(base, max_calls, delay, timeout, only=None, skip_price=False,
        skip_probes=False, probes_only=False, probe_set="all"):
    b = Budget(base, max_calls, delay, timeout)
    report = {"base_url": base, "max_calls": max_calls, "categories": [],
              "global_probes": [], "untested": []}
    if probes_only:
        names, counts = [], {}
        report.update(category_count=None, category_names=[],
                      expected_count=len(EXPECTED_CATEGORIES),
                      missing_vs_taxonomy=[], extra_vs_taxonomy=[],
                      categories_call={"status": None, "error": "skipped_probes_only"})
        return _passes(b, report, names, counts, skip_price=True, skip_probes=False,
                       probe_set=probe_set)
    if only:  # names supplied by caller (e.g. from a prior /api/categories run)
        names, counts = only, {}
        report.update(category_count=len(names), category_names=names,
                      expected_count=len(EXPECTED_CATEGORIES),
                      missing_vs_taxonomy=[], extra_vs_taxonomy=[],
                      categories_call={"status": None, "error": "skipped_only_subset"})
        return _passes(b, report, names, counts, skip_price, skip_probes)
    status, cats, err = b.get("/api/categories")
    report["categories_call"] = {"status": status, "error": err}
    if not isinstance(cats, list) or not cats:
        report["fatal"] = f"/api/categories failed: status={status} err={err}"
        report["calls_used"] = b.calls
        report["call_log"] = b.log
        return report
    names = [c.get("name") for c in cats if isinstance(c, dict)]
    report["category_count"] = len(names)
    report["category_names"] = names
    report["expected_count"] = len(EXPECTED_CATEGORIES)
    report["missing_vs_taxonomy"] = sorted(set(EXPECTED_CATEGORIES) - set(names))
    report["extra_vs_taxonomy"] = sorted(set(names) - set(EXPECTED_CATEGORIES))
    counts = {c.get("name"): c.get("count") for c in cats if isinstance(c, dict)}
    return _passes(b, report, names, counts, skip_price, skip_probes)


def _passes(b, report, names, counts, skip_price, skip_probes, probe_set="all"):
    sampled = {}
    for name in names:  # pass 1: identity / specs / cheapest-top5 purity
        status, data, err = b.get("/api/products/search",
                                  {"category": name, "limit": 10, "currency": "INR"})
        items = data.get("items") if isinstance(data, dict) else None
        entry = {"category": name, "catalog_count": counts.get(name),
                 "search_status": status, "error": err,
                 "total": data.get("total") if isinstance(data, dict) else None}
        if items is None:
            entry.update(verdict="UNTESTED", findings=[],
                         note=f"search failed status={status} err={err}")
            report["untested"].append(f"{name}: category search")
        else:
            entry["top5"] = top5_summary(items)
            entry["findings"] = check_items(name, items)
            entry["verdict"] = severity_of(entry["findings"])
            sampled[name] = items
        report["categories"].append(entry)

    for entry in report["categories"]:  # pass 2: price-filter boundary
        if skip_price:
            entry["price_filter"] = "untested (skipped by flag/budget)"
            continue
        name, items = entry["category"], sampled.get(entry["category"])
        if not items:
            entry["price_filter"] = "untested (no sample)"
            continue
        prices = [p["price"] for p in items if isinstance(p.get("price"), (int, float))]
        if not prices:
            entry["price_filter"] = "untested (no numeric prices in sample)"
            continue
        cap = max(prices)  # boundary: cap == a known item price (inclusive?)
        status, data, err = b.get("/api/products/search",
                                  {"category": name, "limit": 10, "currency": "INR",
                                   "max_price": cap})
        if not isinstance(data, dict) or data.get("items") is None:
            entry["price_filter"] = f"UNTESTED status={status} err={err}"
            report["untested"].append(f"{name}: price-filter check")
            continue
        over = [p for p in data["items"]
                if isinstance(p.get("price"), (int, float)) and p["price"] > cap]
        total_ok = entry["total"] is None or data.get("total", 0) <= entry["total"]
        entry["price_filter"] = {"cap": cap, "total_filtered": data.get("total"),
                                 "total_unfiltered": entry["total"],
                                 "items_over_cap": len(over), "total_monotonic": total_ok}
        if over or not total_ok:
            entry["findings"].append({"severity": "P1", "kind": "price_filter_leak",
                "detail": f"max_price={cap} returned {len(over)} items over cap; "
                          f"total {data.get('total')} vs unfiltered {entry['total']}"})
            entry["verdict"] = severity_of(entry["findings"])

    probes = [  # verified-gap regressions + invalid-input handling
        ("search_q_laptop", {"q": "laptop", "limit": 5}),
        ("search_q_iphone13", {"q": "iPhone 13", "limit": 5}),
        ("smartphones_max_10000", {"category": "Smartphones", "max_price": 10000, "limit": 5}),
        ("invalid_max_price_abc", {"category": "Laptops", "max_price": "abc"}),
        ("invalid_min_gt_max", {"category": "Laptops", "min_price": 50000, "max_price": 10000}),
    ]
    if probe_set == "gaps":
        probes = probes[:3]
    for label, params in ([] if skip_probes else probes):
        status, data, err = b.get("/api/products/search", params)
        probe = {"probe": label, "params": params, "status": status, "error": err}
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            probe["total"] = data.get("total")
            probe["top5"] = top5_summary(data["items"])
            if label.startswith("search_q") or label == "smartphones_max_10000":
                cat = "Laptops" if "laptop" in label else "Smartphones"
                probe["findings"] = check_items(cat, data["items"])
        report["global_probes"].append(probe)

    report["calls_used"] = b.calls
    report["call_log"] = b.log
    return report


def to_markdown(r):
    lines = [f"# 27-category audit run — {r['base_url']}",
             f"Calls used: {r.get('calls_used')}/{r['max_calls']} (GET only, no retries)"]
    if r.get("fatal"):
        return "\n".join(lines + [f"FATAL: {r['fatal']}"]) + "\n"
    lines.append(f"Categories: {r['category_count']} live vs {r['expected_count']} expected; "
                 f"missing={r['missing_vs_taxonomy']} extra={r['extra_vs_taxonomy']}")
    lines += ["", "| Category | Count | Total | Verdict | Top finding |",
              "|---|---:|---:|---|---|"]
    for e in r["categories"]:
        top = e["findings"][0]["detail"] if e["findings"] else "—"
        lines.append(f"| {e['category']} | {e['catalog_count']} | {e['total']} | "
                     f"{e['verdict']} | {top.replace('|', '/')[:140]} |")
    lines += ["", "## Global probes"]
    for p in r["global_probes"]:
        tops = "; ".join(f"{t['name'][:60]} ({t['price']})" for t in p.get("top5", []))
        lines.append(f"- {p['probe']}: status={p['status']} total={p.get('total')} top5: {tops}")
    if r["untested"]:
        lines += ["", "## Untested", *[f"- {u}" for u in r["untested"]]]
    return "\n".join(lines) + "\n"


def self_test():
    """Offline logic check on synthetic items. Makes 0 network calls."""
    bad = [{"name": "Phone Case Cover for iPhone 13", "price": 156,
            "category": "Smartphones", "specs": {"processor": "No Wifi"}},
           {"name": "Phone Case Cover for iPhone 13", "price": 156,
            "category": "Smartphones", "specs": {}}]
    kinds = {f["kind"] for f in check_items("Smartphones", bad)}
    assert {"accessory_in_device_top5", "implausible_price", "duplicate_title",
            "polluted_spec", "missing_specs"} <= kinds, kinds
    good = [{"name": "Samsung Galaxy M05 5G 128GB", "price": 6249,
             "category": "Smartphones", "specs": {"ram": "4 GB"}}]
    assert check_items("Smartphones", good) == []
    assert len(EXPECTED_CATEGORIES) == 27 and len(set(EXPECTED_CATEGORIES)) == 27
    print("self-test OK (0 network calls)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default=DEFAULT_BASE)
    ap.add_argument("--max-calls", type=int, default=60)
    ap.add_argument("--delay", type=float, default=0.4, help="seconds between calls")
    ap.add_argument("--timeout", type=float, default=25)
    ap.add_argument("--out-json")
    ap.add_argument("--out-md")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--only", help="comma-separated category subset; skips /api/categories")
    ap.add_argument("--skip-price-filter", action="store_true")
    ap.add_argument("--skip-probes", action="store_true")
    ap.add_argument("--probes-only", action="store_true")
    ap.add_argument("--probe-set", choices=["all", "gaps"], default="all")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not 1 <= a.max_calls <= 60:
        ap.error("--max-calls must be 1..60 (audit budget cap)")
    report = run(a.base_url, a.max_calls, a.delay, a.timeout,
                 only=[s.strip() for s in a.only.split(",")] if a.only else None,
                 skip_price=a.skip_price_filter, skip_probes=a.skip_probes,
                 probes_only=a.probes_only, probe_set=a.probe_set)
    md = to_markdown(report)
    print(md)
    if a.out_json:
        with open(a.out_json, "w") as fh:
            json.dump(report, fh, indent=1, ensure_ascii=False)
    if a.out_md:
        with open(a.out_md, "w") as fh:
            fh.write(md)
    return 1 if report.get("fatal") else 0


if __name__ == "__main__":
    sys.exit(main())
