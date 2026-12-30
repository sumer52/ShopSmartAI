# ShopSmart AI V4 — 27-Category Audit (2026-12-30)

Scope: read-only audit of the V4 staging catalog. No production deploy, no push,
no DB writes, no POSTs. Script: `scripts/audit_27_categories.py`.
Fix status for every finding below is **pending/unknown** — other agents' fixes
were in progress during this audit and were not verified here; staging still
showed the gaps at run time (~11:02 IST, 2026-12-30).

## Category enumeration (27 — with one discrepancy)

Sources: `backend/taxonomy.py` `DEPARTMENTS` (23 keys + 4 via
`DEPARTMENTS.update(...)` = 27), served DB-driven by `GET /api/categories`
(`backend/main.py:98` → `master.catalog_categories()`, `backend/master.py:276`),
search via `GET /api/products/search` (`backend/master_api.py`, router prefix
`/api`). Live staging returned **27 categories**, but not the same 27:
**`Gaming` (in taxonomy) is absent live; `Other` (not in `DEPARTMENTS`, emitted
by `classify()` fallbacks as `Other`/`Unclassified`) is present with 1,128
records.** Live list with catalog counts:

Appliances 33 · Automotive 1 · Baby Care 2 · Beauty & Personal Care 1,894 ·
Books & Stationery 509 · Cameras 93 · Clothing 7,158 ·
Computer Accessories 5,278 · Fashion Accessories 3,283 · Footwear 1,151 ·
Furniture 6 · Groceries 4,227 · Headphones 732 · Home & Kitchen 592 ·
Laptops 17,031 · Other 1,128 · Other Electronics 153 · Pet Supplies 30 ·
Services & Plans 130 · Smartphones 1,408 · Smartwatches 272 ·
Sports & Fitness 36 · Tablets 58 · Televisions 101 · Tools & Hardware 2 ·
Toys & Games 33 · Watches 309. (Sum = 45,650, matching the known catalog size.)

Note: search `total` is usually lower than catalog count (e.g. Clothing
7,158 → 6,448; Groceries 4,227 → 3,676) because search deduplicates by
fingerprint and filters currency=INR (`master.paginated`). That part is
by-design, but headline counts therefore overstate distinct products.

## Method and call count

**60 GET calls total** (the ~60 budget), sequential, 0.4 s apart, 25 s timeout,
no retries, no auth:

1. Run 1 (34 calls): `/api/categories` + 27 category searches + 1 price-filter
   check + 5 global probes. **Client bug:** urllib raised `IncompleteRead` on
   chunked proxy responses, so 26/27 category searches and 3 probes returned
   no usable body. Verified in this run: category list/counts, Automotive,
   and both invalid-input probes (`max_price=abc` → 422; `min_price>max_price`
   → 422).
2. Diagnostics (2 calls): 1 script re-check (still `IncompleteRead`), 1 `curl`
   (`category=Smartphones&limit=1` → 200, confirmed ₹99 top item + rotated
   specs, below). Script fixed to prefer `requests` when installed.
3. Run 2 (21 calls): category searches (`limit=10`) for the 21 largest/
   highest-risk categories not yet sampled.
4. Run 3 (3 calls): the three verified-gap probes.

Per category (sampled): cheapest-10 page checked for accessory
misclassification in top-5, category mismatch, duplicate titles, implausible
prices (conservative per-category INR floors), missing specs, raw snake_case
spec keys, and polluted spec values; top-5 also manually reviewed. Caveat:
with no `q`, `sort=recommended` returns **cheapest-first**
(`master.paginated` SQL `ORDER BY price`), so "top-5 purity" here is
cheapest-5 identity — exactly where the verified pollution sits. It is not a
recommendation-quality test.

Baseline tests run by this agent, exactly: `audit_27_categories.py --self-test`
(offline synthetic checks) → OK, 0 network calls; `py_compile` on the script →
OK. No backend/frontend tests or builds were run by this agent.

## Global probes (verified gaps reproduce on V4 staging)

| Probe | Result |
|---|---|
| `q=laptop` (total 15,692) | Top-5 all Computer Accessories: "ARTBRIZ Brizberry Mouse Pad…" ₹78, "100+ Pcs Travel Sticker for Laptop…" ₹79, "108+PCS Funny Cat Stickers…" ₹79, "pTron Nexo USB Type C… OTG Adapter" ₹85, "SHIVOID® Pack of 51 Harry Movie Stickers for Laptop…" ₹88. **P1** |
| `q=iPhone 13` (total 15) | Top-4 near-duplicate "SKYCELL Charger Case Cover with Full Cable Protector…" ₹156/₹156/₹157/₹157, then "amazon basics Luxury Paper Thin Case Cover for iPhone 13 / iPhone 14" ₹208. No phone in top-5. **P1** |
| `category=Smartphones&max_price=10000` (total 287) | "Namotel Achhe Din" ₹99, watch strap ₹158, charging cable ₹199, iPhone 15 case ₹242, arm bag ₹249. Price cap itself held; identity failed. **P1** |
| `max_price=abc` | 422 ✓ |
| `min_price=50000&max_price=10000` | 422 ✓ |

Guest `POST /api/chat` → 401 (from parent brief) was **not** re-tested here:
this audit is GET-only by design.

## Per-category verdicts

Severity = worst finding in the sampled cheapest-10 (script heuristic +
manual top-5 review; manual adjustments noted). Fix status for all rows:
**pending/unknown (not verified)**.

| Category | Count → search total | Sev | Evidence (exact names/prices returned) |
|---|---:|---|---|
| Appliances | 33 → 33 | P1 | #1 "Rainbow Dots Air Conditioner AC Remote Holder Stand Organiser…" ₹179 and #5 "Original Air Conditioner Remote Compatible for Samsung…" ₹339, both typed `Air Conditioners` — accessories as appliances. USB hand fans ₹199–₹325 are plausible. 3/10 no specs. |
| Automotive | 1 → 1 | P2 | Only product: "Bosch Wiper Blade 3397016583KTS CLEAR Advantage…" ₹450, empty specs. Price-filter boundary verified here (cap=450 → total 1, nothing over cap) — the only per-category price-filter check completed. |
| Baby Care | 2 → — | UNTESTED | Search not sampled (call budget). Count of 2 itself suggests a stub category. |
| Beauty & Personal Care | 1,894 → 1,643 | P2 | #1 "Indica 10 Minutes Creme Hair Color (Natural Black 1)" **₹1** implausible; then ₹15 soaps, ₹20 razor/talc. Raw keys `pack_size`, `net_weight_g`, `quantity_ml`. |
| Books & Stationery | 509 → 508 | P2 | Identity clean (pencils ₹47–₹56, journal ₹56) but 10/10 sampled items have empty specs+attributes; brand null throughout top-5. |
| Cameras | 93 → 93 | P2 | Top-5 are genuine cameras but all sub-₹1,000 spy/security cams (₹499, ₹629, ₹737.3… "CP PLUS 2.4MP…" ₹737, ₹754.3, ₹758); script floor flags P1, manually P2 (identity correct, price/quality questionable). 10/10 no specs. |
| Clothing | 7,158 → 6,448 | P3 | Identity clean (T-shirts/shorts ₹188–₹239). Raw keys `neck_type`, `sleeve_type`. Largest dedupe gap after Groceries (710). |
| Computer Accessories | 5,278 → 5,246 | P2 | Identity correct for the bucket (cases/cable protectors ₹49–₹64) — this is where device accessories belong — but 10/10 no specs, brand null in top-5. |
| Fashion Accessories | 3,283 → 3,074 | P2 | #2–#5 are beauty products: "Organic Harvest Unisex Sulphate Free Skin Lightening Face Wash 50g" ₹90 and three sheet face masks ₹91, typed `Other Fashion`. #1 tally counter ₹51 typed `Jewellery`. |
| Footwear | 1,151 → 1,035 | P2 | Script PASS, manual fail: #1 "DressBerry Women Pack of 2 Solid Shoe Liners" ₹239, #2 "Dynamocks Unisex Pack Of 3 Solid Shoe Liners" ₹328, #4 shoe liners ₹372 — accessories typed `Shoes` headline the category. |
| Furniture | 6 → — | UNTESTED | Not sampled (budget). 6 records = stub category. |
| Groceries | 4,227 → 3,676 | P2 | Top-5 all **₹1**: "Shree Akshara Premium Tamil Ponni Boiled Rice (1 kg)", "Madhur Sugar (1 kg)", two 1 L sunflower oils, "Aashirvaad Iodized Salt (1 kg)" — placeholder/implausible prices headline cheapest-first. Raw keys `pack_size`, `net_weight_g`, `quantity_ml`. |
| Headphones | 732 → 727 | P2 | #3 "IRONFIX TechMate Gadget Organizer Case \| Travel Electronics Accessories Bag for Charger, Cables, Power Bank, Earphones…" ₹149 typed `Earphones`. Rest genuine earphones ₹118–₹149. Raw keys `connection_type`, `driver_size`. |
| Home & Kitchen | 592 → 530 | P2 | #1 "Scotch Brite Scrub Sponge (Large, Pack of 2)" **₹1**; then ₹12–₹18 cleaning/pooja items. Raw key `pack_size` on 10/10. |
| Laptops | 17,031 → 17,024 | P2 | Identity pure (all laptops) but cheapest-first surfaces obsolete machines: "Lenovo Miix 320… Atom X5-Z8350/ 2GB/ 32GB" ₹6,244, Atom netbooks ₹7,750/₹8,028, Chromebook 4GB ₹8,529. Raw keys on 10/10 (`ram_gb`, `storage_gb`, `refresh_rate_hz`, `graphics_card`, …). Ranking/use-case issue, not identity. |
| Other | 1,128 → 1,119 | P2 | Unclassified bucket (stamp pad ₹41, craft kit ₹46, adhesive ₹50, batteries ₹50/₹55), 10/10 no specs. 1,128 records with no real category; replaces taxonomy's `Gaming`. |
| Other Electronics | 153 → 153 | P2 | DIY modules (buck converter ₹79, tweeter ₹79, exhaust fan ₹80, Bluetooth amplifier ₹103, adapter ₹121), 10/10 no specs. Identity plausible for bucket. |
| Pet Supplies | 30 → — | UNTESTED | Not sampled (budget). |
| Services & Plans | 130 → 130 | P2 | Warranty plans correctly typed `Protection Plans` (₹89–₹99) but 10/10 no specs; near-duplicate plan rows from OneAssist/Onsitego at same prices. |
| Smartphones | 1,408 → 1,408 | **P1** | Top-5: "Namotel Achhe Din" **₹99**, "EDNITA Redmi Watch 2 Lite & Redmi GPS Smart Watch Band Strap…" ₹158, "Vivo Original 44W \| 100W \| 120W Flash Charging USB to C… Charging Wire" ₹199, "EGOTUDE Compatible with iPhone 15 \| Classic Hybrid… Hard Back Cover Case" ₹242, "Sports Bracelet… Universal Arm Bag for Mobile Phone" ₹249 — 4/5 accessories, all typed `Smartphones`. Polluted specs: `battery='4 inches, 720 x 1280 px Display'` (Namotel; curl sample also showed rotated fields: `card='Bluetooth'`, `camera='Android v5.0 (Lollipop)'`, `display='2 MP Rear & 0.3 MP Front Camera'`, `processor='1 GB RAM, 4 GB inbuilt'`); accessory rows carry `model='iPhone 15'/'iPhone 14'/'iPhone 13'`. |
| Smartwatches | 272 → 270 | P2 | Duplicate pairs headline: "Bouncefit D20 Y68 Fitness Band Smartwatch…" ₹399 at #1 and #3; "M I D116 Fitness Band Smart Watch…" ₹399 at #2 and #4 (variant/duplicate rows not deduped in top-5). Raw key `watch_type`. |
| Sports & Fitness | 36 → 34 | P2 | #1 digital watch ₹142, #2 "Ant Esports Carbonflow 120mm Case Fan" ₹179 (PC part) — misclassified; then football ₹259, gym T-shirt ₹319, foot pump ₹359. 10/10 no specs. |
| Tablets | 58 → 58 | P3 | Identity clean (IKALL tablet ₹3,229; Lenovo tabs ₹5,999–₹8,719). Near-duplicate "Lenovo Tab 10.1 Inch… 4 GB RAM + 64 GB ROM" ₹7,990 at #3 and #4. Raw keys `screen_inches`, `ram_gb`, `battery_mah`. |
| Televisions | 101 → 101 | P3 | Cleanest device category: all genuine TVs ₹6,799–₹7,999 (VW/Foxsky 32-inch). Only raw keys (`display_type`, `screen_inches`, `smart_tv`). |
| Tools & Hardware | 2 → — | UNTESTED | Not sampled (budget). 2 records = stub category. |
| Toys & Games | 33 → — | UNTESTED | Not sampled (budget). |
| Watches | 309 → 306 | P3 | Identity clean (kids LED watch ₹174; analogue watches ₹370–₹499, three TIMESMITH variants). Raw key `watch_type` 10/10. |

Summary: **P1: 2 categories (Smartphones, Appliances; global search probes
also P1). P2: 16 categories. P3: 4. PASS: 0** (Footwear's script PASS was a
heuristic miss). **Untested: 5 categories** (Baby Care, Furniture, Pet
Supplies, Tools & Hardware, Toys & Games — combined 73 records).
2+16+4+5 = 27. (Coordinator corrected the P2/P3 counts to match the table
above during integration, 2026-12-30.)

## Cross-cutting findings

1. **Accessory misclassification is concentrated, not universal.** TVs,
   Tablets, Laptops, Watches, Clothing are identity-clean in the cheapest-10;
   Smartphones (4/5 accessories), Appliances (remote holder/remote as
   `Air Conditioners`), Fashion Accessories (face wash/masks), Footwear (shoe
   liners as `Shoes`), Headphones (organizer case as `Earphones`), and
   Sports & Fitness (watch + PC case fan) are not. `taxonomy.py` already has
   accessory-quarantine rules (`mixed_identity`, `identity_device`,
   `DEVICE_ACCESSORY`) — staging data evidently predates or bypasses them for
   these rows (fix status pending/unknown).
2. **Cheapest-first default amplifies every data flaw.** ₹1 groceries/home/
   beauty items and ₹99 phone headline their categories because
   no-`q` search sorts by price ascending. Implausible/placeholder prices
   (₹1, ₹99) need quarantine regardless of sort.
3. **Specs are missing or raw.** 10/10 empty specs in Books & Stationery,
   Cameras, Computer Accessories, Other, Other Electronics, Services & Plans,
   Sports & Fitness; snake_case keys (`ram_gb`, `pack_size`, `watch_type`, …)
   in most other categories — if the UI renders keys verbatim this is the
   "ram gb: 16" issue from the browser audit. Polluted/rotated spec fields
   verified on Smartphones rows.
4. **Duplicates/variants in top-5:** Smartwatches (two exact pairs),
   Tablets (near-dup), `q=iPhone 13` (4 near-identical charger cases).
   Fingerprint dedupe exists in search totals but evidently not across these
   variant rows.
5. **Stub/bucket categories:** Automotive 1, Baby Care 2, Tools & Hardware 2,
   Furniture 6, Other 1,128 unclassified; taxonomy `Gaming` absent live.
   Category chips/counts for these mislead.
6. **What worked:** invalid price inputs → 422 (both probes); `max_price` cap
   mechanically held (Smartphones ≤₹10,000, Automotive boundary); category
   endpoint consistent (counts sum to 45,650).

## Limitations / untested (honest list)

- 5 categories' searches untested (above) — budget spent partly on the
  urllib `IncompleteRead` failure (26 wasted calls). Re-running the script
  fresh (60 calls, `requests` transport) would cover all 27 + price filters.
- Per-category price-filter boundary verified only for Automotive (+ cap
  behaviour on Smartphones probe); other 25 categories untested.
- Facets endpoint (`/api/products/filters`, `/api/categories/{id}/attributes`)
  not called — facet pollution assessed only via item specs.
- `POST /api/recommendations` and `POST /api/chat` not exercised (GET-only
  audit); recommendation purity beyond cheapest-5 search is untested here.
- Sample is cheapest-10 per category only; mid/high-price identity, ratings,
  images, brand facets, and pagination/sort variants untested.
- Price floors and accessory keywords are heuristics: Cameras/Appliances
  flags were manually downgraded; Footwear accessory miss shows false
  negatives exist. Verdicts are sample verdicts, not catalog-wide proof.
- Single staging snapshot ~11:02 IST 2026-12-30; other agents' in-progress
  fixes may change results — re-run script to verify.

## Fix status update (coordinator, 2026-12-30, branch `fix/audit-gaps-v4`)

Fixes landed locally after this audit snapshot; staging still runs the
pre-fix build, so nothing below is live-verified. Detail:
`docs/FIX_REPORT_2026-12-30.md`.

- **Addressed at query time (no DB write needed):** accessory identity guard
  (`backend/identity.py`), search relevance before price, category-browse
  demotion of accessory/implausible rows, implausible-price flagging
  (₹1/₹99 rows demoted, not deleted), budget-band ranking, use-case gates,
  variant dedupe in shortlists, strict price filters (already 422, verified).
  Local probes: `q=laptop` and `Smartphones&max_price=10000` now return real
  devices first.
- **Needs re-migrate/import at promotion:** stored taxonomy/brand
  normalization (accessory rows typed as devices in the DB, junk brand
  facets) — see `docs/PROMOTION_CHECKLIST.md`.
- **Not fixed (data, not code):** placeholder prices, rotated/polluted specs,
  missing specs, raw spec keys in stored data, stub categories, `Other`
  1,128 unclassified, duplicate variant rows in browse. Flagged/demoted
  only; catalog repair pass still required.
- **Verification pending deploy:** fresh 60-call run of
  `scripts/audit_27_categories.py` against staging (covers all 27 +
  price filters), then per-category verdicts above should be re-scored.
