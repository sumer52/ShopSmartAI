# ShopSmart AI — Staging Verification (2026-12-30, post PR #6 merge)

Verdict: **NOT YET LIVE (new build)** — staging backend is up and healthy, but
still serving the **pre-fix build** ~16 minutes after the merge. No deploy
swap (no 502/503 window, no behavior change) was observed in the polling
budget. Production untouched; read-only probes only (~35 GETs, 2 guest chat
POSTs, 2 CORS preflights; no 429s).

Context: PR #6 merged into `shopsmart-v4-advisor` (merge commit `7e23d87`)
at ~17:22 IST, expected to trigger Render staging backend deploy
(`https://shopsmartai-v4-staging.onrender.com`) and a Vercel preview
frontend (protected).

## Deploy timeline (IST, 2026-12-30)

| Time | Observation |
|---|---|
| ~17:22 | PR #6 merged (per coordinator brief) |
| 17:22:55 | First `GET /health` → 200, `assistant_version 0.7.6`, `catalog_count 45650`, Neon PostgreSQL, groq/auth configured, web_search not configured. **No security headers** (new build sets CSP/nosniff/frame/referrer on `/health` — `backend/main.py` `security_and_cache_headers`) |
| 17:23–17:24 | Probes reproduce pre-fix results exactly (table below) → old build |
| 17:23:24–17:37:51 | `GET /health` polled every ~45 s, 20 polls, **all 200, identical body, no security headers, no 502/503** — no swap window seen |
| ~17:38 | Final probes + categories + headers/CORS + guest chat: still pre-fix behavior (below) |

Note: `assistant_version` is `0.7.6` in both old and new code, so version
alone cannot distinguish builds; the discriminators are security headers,
`ui_plan`/`intents` in chat responses, and search ordering — all still
pre-fix.

Possible causes (not distinguishable from outside; needs Render dashboard /
GitHub deployment status): Render auto-deploy not enabled for
`shopsmart-v4-advisor`, build still queued/running, build failed, or a
`[skip render]`-style marker. `gh` CLI is not authenticated in this
environment, so GitHub deployment/commit-status could not be checked.

## Probe results (before = 2026-12-30 morning audit; after = ~17:38 IST)

| Probe | Before (audit doc) | After merge (~17:38 IST) | Pass? |
|---|---|---|---|
| `GET /health` | 200, v0.7.6, 45,650 | 200, v0.7.6, 45,650, no sec. headers | Healthy, but old build |
| `q=laptop&limit=5` (total 15,692) | Mouse pad ₹78, stickers ₹79/₹79, OTG adapter ₹85, stickers ₹88 | **Identical top-5** | ❌ laptops not first |
| `q=iPhone 13&limit=5` (total 15) | 4× SKYCELL charger case ₹156–157, iPhone 13/14 case ₹208 | **Identical top-5** | ❌ accessories first, no phone |
| `category=Smartphones&max_price=10000&limit=5` (total 287) | Namotel ₹99, watch strap ₹158, cable ₹199, iPhone 15 case ₹242, arm bag ₹249 | **Identical top-5**, `data_quality_flags: []` (₹99 not flagged) | ❌ |
| `GET /api/categories` | 27 categories, sum 45,650 (`Other` 1,128 present, `Gaming` absent) | 27 categories, sum 45,650, same counts (Laptops 17,031, Clothing 7,158, Computer Accessories 5,278, Groceries 4,227, Smartphones 1,408, … Automotive 1, Baby Care 2, Tools & Hardware 2, Furniture 6) | ⚠️ unchanged (expected — counts are data, not code) |
| `max_price=abc` / `min_price>max_price` | 422 / 422 | 422 / 422 | ✅ |

## Audit script

`scripts/audit_27_categories.py` is GET-only with a hard call cap (default
60). Because the new build is not live, a full 60-call run would only
reproduce the morning verdicts, so only `--probes-only` was run (5 GETs,
~17:37 IST): all three gap probes reproduce identically; both invalid-input
probes 422. **Per-category verdicts are therefore unchanged vs
`docs/AUDIT_27_CATEGORIES_2026-12-30.md`** (P1: Smartphones, Appliances;
P2: 16; P3: 4; untested: 5) — not because fixes failed, but because they
are not deployed yet. Re-run the full script after the deploy swap is
confirmed.

## Chat verification (guest flow, old build)

Guest contract from frontend code: random 64-hex credential in
`X-ShopSmart-Guest` header, no account needed. Tested with a fresh guest
credential (2 POSTs):

- `POST /api/chat` "Hello" → 200, 0 products. Keys: `text, preferences,
  products, comparison, budget_slider, refinements, choices, mode, provider,
  language, intent, shopping_mode, session_id`. **`ui_plan` and `intents`
  absent** (new-build contract fields) → confirms old build.
- "Best Samsung phone under 20000 with good camera, not refurbished" → 200,
  5 products, all real Samsung phones within budget (Galaxy M05 ₹6,249,
  M07 ₹6,999, M06 5G ₹7,499 ×2 variants, …). No fabricated products seen;
  but **no Best Overall / Best Value picks** (`best_picks` absent) and no
  `ui_plan`/`intents`. Duplicate variant rows still present.
- "iPhone 15 case" and Hinglish turns not run — pointless until new build
  is live; run them in the re-verification pass.

## Security headers & CORS (old build)

- `GET /health` and search responses: **no** CSP, `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, HSTS, or Permissions-Policy. (New
  code sets all of these — another old-build discriminator.)
- CORS: `Origin: https://shopsmartai-app.vercel.app` → no
  `Access-Control-Allow-Origin`; preflight `OPTIONS /api/chat` → 400, no
  ACAO. Same for a random evil origin (correctly rejected, but the
  legitimate frontend origin is also not allowed — `FRONTEND_ORIGINS` on
  Render likely doesn't include the staging/preview origin yet; check when
  the new build deploys, per `docs/PROMOTION_CHECKLIST.md` §2).

## Frontend staging preview

Not verified: the preview URL was not available in the worktree/docs, it is
Vercel-protected (302 per brief), and the Vercel connector is not
connected. Frontend verification needs a Vercel connection or user access
to the preview link. Protection was not bypassed.

## Remaining blockers / next steps

1. **Confirm Render deploy actually triggered** for `shopsmart-v4-advisor`
   @ `7e23d87` (dashboard: auto-deploy setting, build status/logs). This is
   the single blocker for everything else.
2. After swap (security headers on `/health` = quick tell), re-run:
   full `audit_27_categories.py` (60 GETs), the 3 probes, 3–4 guest chat
   turns (greeting / Samsung budget / iPhone 15 case / Hinglish), headers +
   CORS with the real preview origin.
3. Set `FRONTEND_ORIGINS` on Render to include the exact Vercel preview/
   staging origin, or chat from the preview frontend will fail CORS.
4. Frontend preview verification via Vercel connect or user-shared access.

---

## Re-verification after manual Render deploy (2026-12-30, ~17:42–17:55 IST)

Verdict: **STILL OLD BUILD** — the manual deploy of
`shopsmartai-v4-staging` (branch `shopsmart-v4-advisor` @ merge `7e23d87`,
PR #6) had **not** taken effect by ~17:55 IST. No deploy swap was observed.
Read-only probes only: 29 GETs (24 health polls + 3 search probes +
categories + health-with-Origin), 1 CORS preflight (OPTIONS), 5 guest chat
POSTs. No 429s, no DB writes, no deploy/push by this verification.

### Timeline

| Time (IST) | Observation |
|---|---|
| ~17:42 | User reports manual deploy triggered on Render |
| 17:42:39–17:54:24 | `GET /health` polled every ~30 s, **24 polls, all 200**, identical body (`assistant_version 0.7.6`, `catalog_count 45650`, Neon PostgreSQL, groq/auth configured, web_search not configured), **no security headers on any poll** (no CSP / `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy` / HSTS / Permissions-Policy), **no 502/503 swap window** |
| 17:54:31–17:55 | Search probes, categories, headers/CORS, 5 guest chat turns: all reproduce pre-fix behavior exactly (below) |

### Before/after (before = ~17:38 IST run above; after = ~17:54 IST)

| Probe | Before (~17:38) | After manual deploy (~17:54) | Pass? |
|---|---|---|---|
| `GET /health` | 200, v0.7.6, 45,650, no sec. headers | Identical; still no sec. headers | ❌ old build |
| `q=laptop&limit=5` (total 15,692) | Mouse pad ₹78, stickers ₹79/₹79, OTG adapter ₹85, stickers ₹88 | **Identical top-5** | ❌ |
| `q=iPhone 13&limit=5` (total 15) | 4× SKYCELL charger case ₹156–157, iPhone 13/14 case ₹208 | **Identical top-5** | ❌ |
| `category=Smartphones&max_price=10000&limit=5` (total 287) | Namotel ₹99, watch strap ₹158, cable ₹199, iPhone 15 case ₹242, arm bag ₹249, flags `[]` | **Identical top-5**, flags still `[]` | ❌ |
| `GET /api/categories` | 27 categories, sum 45,650 | 27 categories, sum 45,650, same counts (Laptops 17,031, Clothing 7,158, Computer Accessories 5,278, Groceries 4,227, Smartphones 1,408, Other 1,128, … Automotive 1, Baby Care 2, Tools & Hardware 2, Furniture 6; `Gaming` absent) | ⚠️ unchanged (data, not code) |
| Chat "Hello" (guest) | 200, 0 products, no `ui_plan`/`intents` | 200, 0 products, `intent: greeting`, **no `ui_plan`/`intents`/`best_picks`** | ❌ old contract |
| Chat "Best Samsung phone under 20000 with good camera, not refurbished" | 5 Samsung phones in budget, duplicate variants, no best picks | Identical 5 (Galaxy M05 ₹6,249, M07 ₹6,999, M06 5G ₹7,499 ×2 colour variants, M06 5G 128GB ₹7,999); budget respected, none refurbished, **no Best Overall/Value, no `ui_plan`/`intents`/`best_picks`**, duplicates remain | ❌ |
| Chat "iPhone 15 case" | not run | 200, **0 products** — misrouted: "What is your preferred budget for Smartphones?" (accessory treated as phone); no `ui_plan`/`intents` | ❌ accessory routing absent |
| Chat Hinglish "Mujhe 20000 ke andar achha camera wala Samsung phone chahiye" | not run | 200, `language: hinglish`, same 5 Samsung phones ≤₹20,000 as English turn; no `ui_plan`/`intents`/`best_picks` | ⚠️ budget/language OK, new contract absent |
| Chat "HP nahi chahiye, laptop dikhao" (standalone brand exclusion, same guest/session) | not run | 200, `language: hinglish`, **0 products** — asks budget ("Aapka budget kitna hai?…"); exclusion not demonstrable | ❌/untestable on old build |
| Headers + CORS (`Origin: https://shopsmartai-app.vercel.app`) | No sec. headers, no ACAO, preflight 400 | Identical: no sec. headers, no `Access-Control-Allow-Origin` on `/health`; preflight `OPTIONS /api/chat` → **400**, allow-headers/methods present but no ACAO | ❌ |

### Audit script

`scripts/audit_27_categories.py` confirmed GET-only with hard cap (default
60 calls). **Full run deliberately not executed this pass**: the build is
still pre-fix, so 60 calls would only reproduce the morning verdicts, and
24 health polls + 60 audit calls would exceed the ~80-GET budget for this
re-verification. The 3 gap probes + categories above (the audit's global
probes) reproduce identically, so **per-category verdicts remain unchanged
vs `docs/AUDIT_27_CATEGORIES_2026-12-30.md`** (P1: Smartphones, Appliances;
P2: 16; P3: 4; untested: 5). Run the full script only after the swap tell
(security headers on `/health`) appears.

### Frontend preview

Still not verified: Vercel preview remains protected / not connected
(note only, per brief; protection not bypassed).

### Blockers / next steps

1. **The manual deploy did not swap the running instance** within ~12 min
   of polling (and ~33 min after the 17:22 merge). In the Render dashboard
   for `shopsmartai-v4-staging`, check: did the deploy build succeed or
   fail, is it still building/queued, was the deployed commit actually
   `7e23d87` on `shopsmart-v4-advisor`, and are build/start commands
   pointing at the current backend? A failed build leaves the old instance
   serving exactly as observed (no 502/503, no header change).
2. Quick tell when it lands: `curl -I https://shopsmartai-v4-staging.onrender.com/health`
   shows CSP/nosniff/frame/referrer headers.
3. Then re-run this probe set + full `audit_27_categories.py` (60 GETs).
4. Set `FRONTEND_ORIGINS` on Render to include the exact Vercel
   preview/staging origin — preflight from
   `https://shopsmartai-app.vercel.app` still returns 400 with no ACAO.

---

## Final verification — new build live (2026-12-30, ~18:00–18:04 IST)

Verdict: **LIVE WITH GAPS** — the manually deployed build (Render
`shopsmartai-v4-staging`, commit `7e23d87`, deployed 2026-12-30 17:58:58 IST
per Render screenshot; previous builds were old `0e10c21`) is now serving and
the headline search/chat fixes verify live. Remaining gaps: CORS still
rejects the Vercel origin, "iPhone 15 case" chat returns 0 products,
duplicate colour variants remain in chat shortlists, and category-browse
(cheapest-first) pollution persists in several categories (data-level, see
audit below). Read-only benign probes only: **67 GETs** (5 manual + 60 audit
script + 2 CORS-origin GETs), **1 CORS preflight (OPTIONS), 5 guest chat
POSTs**. No 429s, no writes/deploys/pushes. Production untouched.

### Health & security headers

`GET /health` → 200 at 18:00 IST: `status ok`, Neon PostgreSQL,
`catalog_count 45650`, `assistant_version 0.7.6`, groq/auth configured,
web_search not configured, `v3_schema_ready`/`master_catalog_ready` true.
Security headers now present on `/health` and API/search responses (absent on
old build): CSP `default-src 'none'; frame-ancestors 'none'`,
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, HSTS `max-age=31536000; includeSubDomains`,
`Permissions-Policy: camera=(), microphone=(), geolocation()`. This is the
new-build tell that was missing in both earlier passes.

### Search probes — before/after

| Probe | Before (old build, ~17:54 IST) | After (new build, ~18:01 IST) | Pass? |
|---|---|---|---|
| `q=laptop&limit=5` (total 15,692) | Mouse pad ₹78, stickers ₹79/₹79, OTG adapter ₹85, stickers ₹88 | All real laptops: Lenovo Yoga Slim 7 Ultra 9 ₹109,990; Primebook 2 Neo ₹14,990; ASUS Vivobook 14 ₹47,990; Acer Nitro V 15 ₹68,990; ASUS Vivobook 15 ₹33,990 | ✅ |
| `q=iPhone 13&limit=5` (total 15) | 4× SKYCELL charger case ₹156–157, iPhone 13/14 case ₹208 | Apple iPhone 13 128GB ₹43,900; iPhone 13 ₹62,999; 256GB ₹72,999; 512GB ₹91,999; then SKYCELL charger case ₹156 at #5 | ✅ phones first |
| `category=Smartphones&max_price=10000&limit=5` (total 287) | Namotel ₹99, watch strap ₹158, cable ₹199, iPhone 15 case ₹242, arm bag ₹249, flags `[]` | All real phones ≤₹10,000: Samsung Galaxy M06 5G ₹7,499; Vivo Y25 ₹7,499; JioPhone Next ₹7,499; Galaxy M06 5G (other colour) ₹7,499; Redmi A4 5G ₹7,499 | ✅ (colour-variant duplicate at #1/#4 remains) |
| `GET /api/categories` | 27 categories, sum 45,650 | Identical: 27, sum 45,650 (Laptops 17,031, Clothing 7,158, Computer Accessories 5,278, Groceries 4,227, Smartphones 1,408, Other 1,128, … Automotive 1, Baby Care 2, Tools & Hardware 2, Furniture 6; `Gaming` absent, `Other` present) | ⚠️ unchanged (data, not code) |
| Invalid inputs (in audit) | `max_price=abc` 422; `min>max` 422 | 422 / 422 | ✅ |

### Full 27-category audit (`scripts/audit_27_categories.py`, 60/60 GETs)

GET-only, hard cap 60 confirmed from `--help`/source; run in full against
staging. All 27 categories sampled (0 untested, vs 5 untested in the morning
audit) and **all 27 per-category price-filter checks passed** (0 items over
cap, monotonic totals). Script verdicts: **P1: 1, P2: 12, P3: 13,
PASS(sample): 1** — vs morning manual verdicts P1: 2, P2: 16, P3: 4,
untested: 5 (`docs/AUDIT_27_CATEGORIES_2026-12-30.md`). Heuristic caveats
below mean the script counts flatter the result.

| Category | Morning | Now (script) | Note |
|---|---|---|---|
| Smartphones | P1 | **P1** | Improved: Namotel ₹99/strap/cable/case/arm-bag gone from cheapest-5; now Lava keypad phones ₹1,099/₹1,132/₹1,132 (duplicate pair) then **2× Ambrane MagSafe power bank ₹1,199 at #4/#5** (accessory in device top-5, polluted `model='iPhone 12'`) |
| Appliances | P1 | P2 | **Unchanged top-5**: AC remote holder ₹179 at #1, AC remote ₹339 at #5, both typed `Air Conditioners`; script only flags sub-₹200 price |
| Automotive | P2 | P2 | Single wiper blade ₹450, empty specs |
| Baby Care | untested | P2 | 2/2 empty specs |
| Beauty & Personal Care | P2 | P3 | ₹1 Indica hair colour still #1; raw spec keys |
| Books & Stationery | P2 | P2 | 10/10 empty specs |
| Cameras | P2 | P2 | 10/10 empty specs |
| Clothing | P3 | P3 | Raw spec keys only |
| Computer Accessories | P2 | P2 | 10/10 empty specs |
| Fashion Accessories | P2 | P3 | Face wash ₹90 + 3 sheet masks ₹91 still #2–#5 |
| Footwear | P2 (manual) | PASS(sample) | Heuristic miss, as in morning: shoe liners still #1/#2/#4 typed `Shoes` |
| Furniture | untested | P3 | 6 records, 1/6 empty specs |
| Groceries | P2 | P3 | **₹1 items still #1–#5** (rice/sugar/oils/salt) |
| Headphones | P2 | P3 | Gadget organizer case ₹149 still #3 typed `Earphones` |
| Home & Kitchen | P2 | P3 | ₹1 scrub sponge still #1 |
| Laptops | P2 | P3 | Cheapest-first obsolete Atom/Chromebook machines ₹6,244–₹8,900 still headline browse; raw spec keys |
| Other | P2 | P2 | 1,128 unclassified, 10/10 empty specs |
| Other Electronics | P2 | P2 | 10/10 empty specs |
| Pet Supplies | untested | P3 | Raw spec keys |
| Services & Plans | P2 | P2 | 10/10 empty specs |
| Smartwatches | P2 | P3 | Duplicate pairs still #1/#3 and #2/#4 (₹399) |
| Sports & Fitness | P2 | P2 | Digital watch ₹142 #1, PC case fan ₹179 #2 still misclassified |
| Tablets | P3 | P3 | Raw spec keys |
| Televisions | P3 | P3 | Raw spec keys |
| Tools & Hardware | untested | P2 | 2/2 empty specs |
| Toys & Games | untested | P2 | 10/10 empty specs |
| Watches | P3 | P3 | Raw spec keys |

Net: query-time guards fixed the searched/device probes; stored-data
pollution (accessory rows typed as devices/appliances/footwear, ₹1/₹99
placeholder prices, empty/raw/polluted specs, duplicate variants, stub
categories, `Other` 1,128) is demoted in search but **not cleaned**, and
still headlines cheapest-first category browse in the rows noted above.

### Chat verification (guest, fresh random 64-hex `X-ShopSmart-Guest` per turn)

New contract fields `ui_plan` and `intents` present on every turn (absent on
old build); `best_picks` present on recommendation/search turns.

- **"Hello"** → 200, 0 products, `intent/intents: greeting`,
  `ui_plan.response_type: greeting`, components = text + quick_replies only
  (no product cards). ✅ plain greeting.
- **"Best Samsung phone under 20000 with good camera, not refurbished"** →
  200, `intents: [recommendation, brand_preference, search]`,
  `ui_plan: recommendation, budget_known: true`, chips
  [Smartphones, Under ₹20,000, Samsung], 5 product cards, all Samsung
  ≤₹20,000: Galaxy M35 5G ₹18,999, A17 5G ₹18,999, M36 5G ₹15,499,
  A35 5G ₹19,370, A35 5G ₹19,292. `best_picks.best_overall` = Galaxy M35 5G
  ₹18,999; `best_value` = Galaxy M36 5G ₹15,499. Criteria carry
  `exclude_condition: refurbished`, `max_price: 20000`; no refurbished
  titles. ⚠️ Gaps: A35 colour variants (Awesome Navy/Iceblue) both in
  top-5 — duplicate variants not fully deduped; `condition: unknown` on
  picks; "good camera" not captured in criteria (`attributes: {}`) and
  best-overall lists "camera specification unknown" as an unknown.
- **"iPhone 15 case"** → 200, `intents: [search]`, routed correctly to
  `category: Computer Accessories`, `product_type: Device Accessories`,
  `q: iphone 15 case` (old build asked for a smartphone budget) — but
  **0 products**, `ui_plan` empty_state, "No recorded products match…".
  ⚠️ Accessory routing fixed, retrieval empty despite cases existing in
  the catalog (e.g. iPhone 15 case row seen in Smartphones data).
- **Hinglish "Mujhe 20000 ke andar achha camera wala Samsung phone
  chahiye"** → 200, `language: hinglish`, Hinglish reply text, same 5
  Samsung phones ≤₹20,000, same best picks, `ui_plan` product_cards +
  chips. ✅ (same duplicate-variant caveat).
- **"HP nahi chahiye, laptop dikhao under 60000"** → 200,
  `language: hinglish`, `intents: [search, brand_exclusion]`,
  criteria `exclude_brands: [HP]`, `max_price: 60000`, chips
  [Laptops, Under ₹60,000, Not HP]; 5 laptops, all Asus/Acer ≤₹60,000
  (₹59,990/₹58,990/₹56,990/₹50,990/₹46,990), no HP.
  `best_overall` ASUS Vivobook 15 i7 ₹59,990; `best_value` Acer Aspire
  Lite ₹46,990. ✅ brand exclusion works standalone.

### CORS & headers on API

Security headers present on API responses (above), but CORS still rejects
the Vercel origin: preflight `OPTIONS /api/chat` with
`Origin: https://shopsmartai-app.vercel.app` → **400 "Disallowed CORS
origin"**, allow-headers/methods/max-age present but **no
`Access-Control-Allow-Origin`**; `GET /health` and search with that Origin
also return no ACAO. Identical to old build — `FRONTEND_ORIGINS` on Render
still does not include this origin (exact staging/preview origin still to
be set/confirmed).

### Remaining blockers

1. **Frontend preview (Vercel)** — not verified: preview is
   Vercel-protected and the Vercel connector is not connected; protection
   not bypassed. Needs Vercel connection or user-shared preview access,
   then frontend headers/chat/CORS E2E from the real preview origin.
2. **`FRONTEND_ORIGINS`** — set on Render to the exact Vercel
   staging/preview (and later production) origins; until then browser chat
   from the frontend fails CORS (preflight 400 above).
3. **Migration manifest / catalog repair** — stored taxonomy/brand
   normalization and placeholder-price/spec cleanup still pending
   (`docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`,
   `docs/PROMOTION_CHECKLIST.md` §3): snapshot/backup, dry-run
   re-migration, diff counts vs 45,650 baseline before any write. This is
   what clears the remaining browse pollution (power banks in Smartphones,
   remote holder in Appliances, ₹1 groceries, shoe liners, `Other` 1,128,
   `Gaming` absent).
4. **Retailer authorization** — retailer offers/permitted reviews = 0
   (content-rights blocker, promotion checklist §0); live picks confirm
   `retailer: null`, `purchase_url: null`, "no verified purchase link",
   price freshness unknown. Promote only with honest UI or after
   authorization.
5. Smaller live gaps found this pass: "iPhone 15 case" chat empty result,
   duplicate colour variants in chat top-5, camera criterion not captured
   from "good camera". Plus checklist items not run here: signed-in E2E,
   real-device, Lighthouse, promptfoo/live Groq eval.

---

## Fix pass for final-verification gaps (2026-12-30, local only — not deployed)

Code fixes for the six gaps above, in the local worktree only. No push,
deploy, or DB write was made; stored catalog pollution is handled
query-time. Re-verify live after the next staging deploy.

1. **CORS** — `backend/main.py`: robust `FRONTEND_ORIGINS` parsing
   (comma/semicolon/space, quotes, trailing slash/path stripped,
   duplicates removed; wildcard/malformed entries dropped with a
   warning, never widened; `allow_credentials=False` unchanged).
   Known first-party origins (production
   `https://shopsmartai-app.vercel.app`, staging preview
   `https://shopsmartai-9bjr6qpen-sumer7.vercel.app`, localhost dev)
   are always allowed so a stale Render env cannot lock out the real
   frontend; allowed origins are logged at startup (no secrets).
   **User dashboard step — set on Render exactly:**
   `FRONTEND_ORIGINS=https://shopsmartai-app.vercel.app,https://shopsmartai-9bjr6qpen-sumer7.vercel.app,http://localhost:5173,http://127.0.0.1:5173`
   (update the preview origin when Vercel rotates it; new preview
   origins must be added there, they are not wildcard-matched).
2. **Duplicate colour variants** — expanded colour/finish vocabulary
   (Awesome Navy/Iceblue, Blazing Black, Mint Green, …), spec-aware
   variant signature (RAM/storage/size kept separate), one slot in
   search, category browse, chat shortlist and best picks, with
   `variant_options`/`variant_colours`/`variant_count` kept and shown
   on cards. Price differences between colour rows no longer split
   the slot.
3. **"iPhone 15 case"** — explicit accessory queries search across
   stored categories by accessory identity + exact device
   compatibility (case/cover/back-cover wording; iPhone 15 Pro and
   charger cases excluded; the phone itself never returned), show
   results without a budget question, and offer broader accessory
   alternatives on an honest empty.
4. **"good camera" priority** — camera/battery/display/performance
   priorities captured (EN + Hinglish/Hindi) into conversation state
   and `criteria.priorities` (not SQL attribute filters), shown as
   filter chips, used in ranking feature profiles, and explained per
   product (`priority_evidence` + reason text, recorded values only).
5. **Category-browse pollution** — strict browse now applies the
   identity guard query-time (power bank out of Smartphones, AC
   remote holder/remote out of Appliances, shoe liners out of
   Footwear, face masks out of Fashion Accessories, organizer out of
   Headphones, PC case fan out of Sports & Fitness), dedupes colour
   variants (Lava/smartwatch pairs), demotes ₹1–₹5 placeholder prices
   in every category and obsolete Atom/Celeron/Pentium laptops in
   default (recommended) browse, and reports the strict browsable
   total (`/api/categories` remains the stored count; facets expose
   both `count` and `stored_count`). Explicit `price_asc` keeps price
   order after the same identity quarantine + dedupe. Quarantined
   rows stay findable by explicit search for what they actually are,
   with data-quality flags (including `model='iPhone 12'`-style
   compatibility-model pollution). No DB write; catalog repair /
   re-migration is still the durable cleanup.
6. **Condition unknown vs new** — excluding refurbished no longer
   claims verified new anywhere (constraints, best picks, product
   records, cards/details): `condition: unknown` +
   "Condition unknown — not verified new" unless a recorded condition
   exists; only explicit "new only" requires verified new.

Tests: backend baseline 223 passed / 1 failed (pre-existing missing
`numpy` in the venv) / 1 skipped → after: 245 passed / same 1 failed /
1 skipped (22 new regression tests in
`tests/test_staging_gaps_2026_12_30.py`, live-like fixtures with
simulated stored pollution). Frontend 16 → 17 tests passed,
`npm run check` and `npm run build` pass.

Remaining blockers: deploy + live re-verification (incl. full
27-category audit), Render `FRONTEND_ORIGINS` value above, Vercel
preview verification, catalog repair/re-migration for stored data,
retailer authorization. First strict browse of a large category
(e.g. Laptops, 17k rows) pays a one-off identity scan (~2 s
synthetic); results are cached 45 s like facets.

---

## PR #7 live verification (2026-12-30, ~18:18–18:27 IST)

Verdict: **LIVE — all six PR #7 gap fixes verify functionally, but NOT
promotion-ready: severe latency / instability under laptop-scale queries.**
User-confirmed Render live commit `557feab` + `FRONTEND_ORIGINS` set.
Read-only probes only: **87 GETs** (27 manual incl. 6 health polls during
the 502 window + 60/60 audit script), **3 CORS preflights (OPTIONS),
5 guest chat POSTs**. No 429s, no writes/deploys/pushes. Production
untouched; Vercel preview not browser-verified (protected, not bypassed).

### Stability incident (new, blocking)

First `q=laptop` search timed out at 30 s, then **all search endpoints
returned Render 502** (8/8) and `/health` 502 once; instance recovered
~18:20 IST (health 200s thereafter). Even after recovery, laptop-scale
work is far too slow: `q=laptop` **54 s**, chat "HP nahi chahiye, laptop
dikhao under 60000" **49 s**, chat "iPhone 15 case" **36 s** (search API
same query 5.2 s; Samsung chat 5.9 s, Hinglish 4.3 s, greeting 0.5 s).
Whether the 502 was OOM, worker timeout, or a restart cannot be told from
outside — check Render logs/metrics for ~18:18–18:20 IST. Query-time
identity scans over the 17k-row Laptops category are the prime suspect
(local note already flagged a ~2 s synthetic scan; live is ~25× that).

### Health & CORS

`GET /health` → 200, `status ok`, Neon PostgreSQL, `catalog_count 45650`,
`assistant_version 0.7.6`, groq/auth configured, web_search not
configured, `v3_schema_ready`/`master_catalog_ready` true; full security
header set present (CSP `default-src 'none'; frame-ancestors 'none'`,
nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, HSTS,
Permissions-Policy).

CORS fixed: preflight `OPTIONS /api/chat` and actual `GET /health` with
`Origin: https://shopsmartai-app.vercel.app` and with preview origin
`https://shopsmartai-9bjr6qpen-sumer7.vercel.app` → **200 with exact
`Access-Control-Allow-Origin`** echo (allow-headers include
`X-ShopSmart-Guest`); evil origin `https://evil.example.com` → preflight
**400 "Disallowed CORS origin"**, no ACAO on actual request. Chat POSTs
with the production Origin also returned exact ACAO. (Before: preflight
400, no ACAO for the legitimate origin.)

### Search / browse — before (7e23d87) / after (557feab)

| Probe | Before | After | Pass? |
|---|---|---|---|
| `q=laptop&limit=5` | Real laptops top-5, total 15,692 | Same real-laptop top-5 (Yoga Slim 7 ₹109,990 … Vivobook 15 ₹33,990), total 14,806 (deduped) — but **54 s** and first attempt timed out into the 502 window | ⚠️ correct, too slow |
| `q=iPhone 13&limit=5` | 4 phones then charger case, total 15 | Same top-5, total **10** (charger-case colour variants collapsed, `variant_count 4`) | ✅ |
| `category=Smartphones&max_price=10000` | Real phones, Galaxy M06 colour duplicate #1/#4, total 287 | No duplicates: M06 5G ₹7,499 (`variant_colours [Sage Green, Blazing Black]`), Vivo Y25, JioPhone Next, Redmi A4 5G (variants collapsed), Redmi 9 Activ… total 241 | ✅ |
| Browse Smartphones (cheapest) | Lava keypads + duplicate pair, **2× Ambrane power bank #4/#5**, total = stored | Power banks gone; Lava A3 ₹1,099, Lava A2 ₹1,132 ×2, A3 Torch ₹1,209, Nokia 105 Plus ₹1,299… strict total 1,282/1,408 stored. ⚠️ Lava A2 Dark Blue/Blue duplicate pair remains #2/#3 | ✅ mostly |
| Browse Appliances | **AC remote holder ₹179 #1**, AC remote ₹339 #5 | Remote holder/remote gone; portable USB fans ₹199–₹540 top-10, strict total 26/33 stored | ✅ |
| Browse Footwear | Shoe liners #1/#2/#4 typed `Shoes` (script PASS miss) | Shoe liners gone; flip-flops/flats ₹363–₹499, strict total 753/1,151. ⚠️ Lakme lip colour ₹400 at #5 typed `Shoes` — residual pollution now visible | ✅ mostly |
| Browse Groceries | **₹1 items #1–#5** | ₹1 demoted: cheapest ₹9 lemon rice paste, then real ₹10 small items, strict total 3,376/4,227 | ✅ |
| `q=iPhone 15 case&limit=10` (search API) | (chat: 0 products) | **Total 50, all real iPhone 15 back-cover cases** ₹180–₹989 (TheGiftKart, EGOTUDE, Spigen, Zapcase…), no phone, no Pro/charger cases | ✅ |

### Full 27-category audit (`scripts/audit_27_categories.py`, 60/60 GETs)

Verdicts: **P1: 0, P2: 13, P3: 12, PASS(sample): 2** — vs previous build
P1: 1, P2: 12, P3: 13, PASS: 1. Smartphones P1→P2 (power-bank pollution
gone; remaining finding is raw snake_case spec keys), Furniture P3→PASS,
Footwear PASS again (but see lipstick caveat above — heuristic miss),
Appliances still P2 only because the ₹199 fan is under the script's ₹200
floor. All 27 price-filter checks passed; invalid inputs 422/422; global
probes match the manual results above. Remaining P2s are data-quality,
not identity pollution: 10/10 empty specs in Books & Stationery, Cameras,
Computer Accessories, Other, Other Electronics, Services & Plans, Sports
& Fitness, Toys & Games (plus stub Automotive 1 / Baby Care 2 / Tools &
Hardware 2), and `Other` 1,128 stored (889 strict) with `Gaming` still
absent. Strict browsable totals are now well below stored counts
(e.g. Clothing 4,351/7,158, Fashion Accessories 2,271/3,283, Laptops
15,871/17,031) — quarantine + variant dedupe working query-time; stored
data still uncleaned.

### Chat verification (guest, fresh 64-hex `X-ShopSmart-Guest` per turn)

- **"Hello"** → 200, 0 products, greeting `ui_plan` (text + quick
  replies). ✅
- **"Best Samsung phone under 20000 with good camera, not refurbished"**
  → 200, `priorities: ["camera"]` in criteria + preferences, "Camera
  priority" chip, `use_case: photography`; 5 distinct Samsung phones
  ≤₹20,000 (Galaxy F41 ₹19,999, M34 5G ₹16,999, M32 Prime ₹14,859, M32
  ₹14,490, M33 5G ₹19,499), **no colour-variant duplicates**,
  `priority_evidence` recorded rear camera 64/64/64/64/50 MP,
  `best_picks` present (best overall Galaxy F41 ₹19,999). Condition
  honest everywhere: `condition: unknown`,
  "Condition unknown — not verified new", best-pick unknowns state
  excluding refurbished does not verify new. ✅ all three prior gaps
  (camera capture, duplicates, condition honesty) fixed.
- **"iPhone 15 case"** → 200, **50 matching, 5 products** (was 0). ⚠️
  Ranking gap: #1–#3 are camera-lens/screen protectors (₹109) and
  best-overall is a lens protector; real cases at #4 (ZedGear silicone
  ₹119) and #5 (WOW IMAGINE back cover ₹129). Retrieval fixed, accessory
  sub-type ranking not. 36 s latency.
- **Hinglish "Mujhe 20000 ke andar achha camera wala Samsung phone
  chahiye"** → 200, `language: hinglish`, Hinglish reply, same 5 phones,
  camera priority + chip captured. ✅
- **"HP nahi chahiye, laptop dikhao under 60000"** → 200, hinglish,
  `exclude_brands: [HP]`, "Not HP" chip, 5 Asus/Acer laptops ≤₹60,000,
  no HP, best overall ASUS Vivobook 15 i7 ₹59,990. ✅ (49 s latency.)

### Remaining blockers

1. **Performance/stability (new P1)** — 502 window on first laptop
   search; 36–54 s laptop/accessory-chat responses. Profile the
   query-time identity scan on Render's instance size (cache, index, or
   precompute strict-browse rows); check Render logs for the
   ~18:18–18:20 IST crash before promotion.
2. **Accessory sub-type ranking** — "iPhone 15 case" chat leads with
   lens/screen protectors; cases must outrank protectors for case
   queries (search API already returns pure cases).
3. **Residual browse pollution** — Lava A2 colour duplicate pair,
   Lakme lip colour in Footwear; stored-data repair/re-migration still
   the durable fix (manifest/checklist §3), incl. `Other` 1,128,
   `Gaming` absent, empty-spec categories, stub categories.
4. **Frontend preview (Vercel)** — still not browser-verified (protected
   preview, no Vercel connection; protection not bypassed). CORS now
   allows both known origins, so E2E should work once access exists;
   new preview origins still need adding to `FRONTEND_ORIGINS`.
5. **Retailer authorization** — unchanged: `retailer: null`,
   `purchase_url: null`, price freshness unknown on live picks.
6. Checklist items still not run: signed-in E2E, real-device,
   Lighthouse, promptfoo/live Groq eval.

---

## Perf P1 + accessory ranking fix pass (2026-12-30, local only — not deployed)

Local worktree only; no push/deploy/DB write. Re-verify live after the
next staging deploy (steps at the end).

### Root cause (profiled, synthetic 17k-laptop fixture)

`scripts/perf_profile.py` builds an isolated catalog (17,000
laptop-like rows + phones/footwear/iPhone accessories/filler = 25,325
rows; live is 45,650, so live scans are proportionally larger) and
times the failing paths. cProfile of `q=laptop` before the fix:
`all_matches` fetched full payload+attributes+metadata JSON for all
~15k matches and `record()` ran identity classification per row
(`primary_identity`: ~836k regex searches, ~43% of the request), then
relevance + variant dedupe over the full set. Search had **no cache**,
facets/count/chat each repeated the full scan independently (iPhone
case chat re-scanned the whole catalog ~5× via the accessory fallback),
cache TTL was 45 s, concurrent identical requests were not coalesced,
and every DB transaction opened a fresh Neon connection. Locally 5
concurrent `q=laptop` took 27 s wall — on Render's shared CPU/512 MB
that is the 502 window.

### Fixes

- **Light candidate pools** (`backend/master.py`): search/browse/
  count/facets/recommend rank light columns (id/name/price/brand/
  category/type/rating/review/discount + attributes only when scoring
  needs them; dedupe spec keys via SQL JSON extraction). Full records
  are hydrated only for the displayed page/shortlist. Scoring math and
  pool statistics unchanged; totals/top results identical on the
  fixture except the intended ranking/pollution fixes below.
- **Shared, coalesced, bounded caches**: one light pool serves the
  concurrent search+filters+price-range calls; per-key request
  coalescing (identical concurrent requests wait for one computation);
  sorted-page, strict-browse, facet, count and rank caches with longer
  TTLs (600/180/300 s; catalog changes only on import/migration, which
  clear caches); pool cache capped at 3 pools/60k rows; heavy-work
  concurrency gate (default 2) so distinct heavy scans queue instead
  of stampeding/OOMing. No more `deepcopy` of 17k browse rows.
- **Identity fast paths** (`backend/identity.py`): clear device titles
  with no accessory/plan trigger words resolve in a few regexes
  instead of ~50 (any trigger word falls through to the full chain);
  precompiled patterns; bounded LRU caches for accessory evidence,
  variant keys, colours, CPU tier, accessory match, browse exclusion.
- **Accessory fallback SQL prefilter**: device-token + kind-word LIKE
  superset filter before exact `accessory_match` (was a full-catalog
  Python scan per chat turn).
- **Postgres connection pool** (`backend/catalog.py`, default 4,
  `SHOPSMART_DB_POOL=0` disables) + single-connection facet
  aggregation; evidence image probe cached 60 s (DB-keyed).
- **Startup cache warm-up** (background thread, Postgres only unless
  `SHOPSMART_WARM_CACHE=1`): facets + strict browse for the 3 largest
  categories, sequential and heavy-gated, so the first user search
  after a deploy does not pay the cold scan.
- **Timing logs/metrics**: `shopsmart.perf` slow-op logs (operation +
  row count only, no query text/secrets), slow-request log ≥2 s,
  `/health` now includes cache entry/row counts, `/api/metrics` adds
  `max_ms`.
- **Accessory sub-type ranking**: primary sub-type by first accessory
  noun ("Camera Lens Protector Case Cover" is a protector; "Case Cover
  with Tempered Glass" is a case). Exact sub-type ranks first in chat
  recommend, search relevance, accessory fallback and best picks
  (best overall/value/`more`); best-pick constraints expose
  `accessory_kind`. "iPhone 15 case" now leads with real back covers.
- **Residuals**: variant dedupe treats a missing recorded spec as
  compatible (not a conflict) while still splitting conflicting
  RAM/storage — Lava A2 Dark Blue/Blue share one slot with variant
  colours kept; makeup identity rule (lipstick/lip colour/nail
  polish/kajal/…) quarantines Lakme lip colour from Footwear strict
  browse (lipstick holders/organizers are not makeup).

### Measured before/after (local synthetic, cold = caches cleared)

| Path | Before cold | Before warm | After cold | After warm |
|---|---|---|---|---|
| search `q=laptop` | 6,394 ms | 3,472 ms | 1,557 ms | 3 ms |
| strict browse Laptops | 3,847 ms | 92 ms | 1,137 ms | 3 ms |
| facets `q=laptop` | 5,448 ms | 0 ms | 1,270 ms | 0 ms |
| count `q=laptop` | 5,466 ms | 2,507 ms | 912 ms | 0 ms |
| recommend laptops excl. HP ≤₹60k | 2,032 ms | 0 ms | 645 ms | 0 ms |
| chat HP-exclusion laptop | 10,548 ms | 267 ms | 4,724 ms | 246 ms |
| search `q=iPhone 15 case` | 407 ms | 371 ms | 84 ms | 2 ms |
| chat "iPhone 15 case" | 2,322 ms | 794 ms | 705 ms | 51 ms |
| 5 concurrent `q=laptop` (wall) | 27,476 ms cold / 22,352 ms warm | | 1,295 ms cold / 13 ms warm | |

Targets met locally: warm p95 ≪2 s, cold <5 s, no timeout/error under
5 concurrent searches. Totals and top results unchanged except:
iPhone-case top is now a real back cover (was lens protector),
Footwear strict total drops by the lip-colour row.

Tests: backend 245 passed / 1 failed (pre-existing missing `numpy`) /
1 skipped → **254 passed / same 1 failed / 1 skipped** (9 new in
`tests/test_perf_ranking_2026_12_30.py`). Frontend 17 passed
(unchanged).

### Deploy + live re-verify steps

1. Branch + PR from this worktree; merge to staging branch; let Render
   deploy; confirm live commit + `/health` 200 with `cache` field.
2. Wait ~1 min for cache warm-up; check Render logs for `cache_warm`
   and any `slow_op`/`slow_request` lines; check memory graph.
3. Probe (read-only): `q=laptop&limit=5` ×3 (first may be cold),
   5 concurrent `q=laptop`, strict browse Laptops/Smartphones/
   Footwear (Lava pair gone, no lip colour), `q=iPhone 15 case`,
   chat "iPhone 15 case" (cases first, best pick is a case), chat
   HP-exclusion laptop, Samsung/Hinglish/greeting sanity.
4. Re-run `scripts/audit_27_categories.py`; confirm no 502s and
   laptop-scale responses in low seconds.
5. Still check Render logs/metrics for the original 18:18–18:20 IST
   window (OOM vs restart) before promotion.

### Remaining risks

- Render free tier (512 MB/shared CPU) is still the ceiling: cold
  distinct heavy queries queue behind the heavy gate (by design —
  latency instead of 502/OOM); a larger instance is the durable fix
  if audit/chat concurrency grows.
- In-process caches are per-instance and TTL-bound (≤600 s): direct
  DB edits outside import/migration can be stale up to the TTL, and
  multiple instances would each warm separately.
- Local numbers are SQLite on a fast CPU; Neon network latency is
  mitigated by pooling/light rows but live timings must be confirmed
  in step 3 above.

---

## PR #8 live verification — perf + accessory ranking (2026-12-30, ~18:50–18:53 IST)

Verdict: **PERF/STABILITY: PROMOTION-READY (qualified) — the 502/36–54 s
P1 is resolved live; no 502/timeout/429 in this pass. NOT fully
promotion-ready overall**: chat accessory ranking still leads with a
screen protector, the Lava colour-duplicate pair remains, and a cold
distinct laptop chat still takes ~11 s. User deployed Render latest
commit `4243863` (PR #8). Read-only probes only: **74 GETs** (14 manual
+ 60/60 audit script), **5 guest chat POSTs, 2 CORS preflights
(OPTIONS)**. No writes/deploys/pushes; production untouched; Vercel
preview not browser-verified (protected, not bypassed).

### Health (new build confirmed on first poll)

`GET /health` → 200 in 1.00 s at ~18:50 IST, no polling needed:
`status ok`, Neon PostgreSQL, `catalog_count 45650`,
`assistant_version 0.7.6`, groq/auth configured, web_search not
configured, `v3_schema_ready`/`master_catalog_ready` true, and the new
**`cache` field present** (`pool_entries 0, pool_rows 0,
browse_entries 3, facet_entries 3, sorted_entries 0, rank_entries 0` —
startup warm-up had populated browse/facet caches). Full security
header set present (CSP `default-src 'none'; frame-ancestors 'none'`,
nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
HSTS `max-age=31536000; includeSubDomains`, Permissions-Policy).

### Timing before/after (before = PR #7 live ~18:18–18:27 IST; after = PR #8 live)

| Path | Before (PR #7 live) | After (PR #8 live) | Local synthetic (for ref) |
|---|---|---|---|
| search `q=laptop&limit=5` #1 (cold-ish) | 54 s (first attempt timed out into 502 window) | **6.85 s**, total 14,804, same real-laptop top-5 | 1.5 s cold |
| `q=laptop` #2 / #3 sequential (warm) | — | **0.15 s / 0.15 s** | 3 ms warm |
| 5 concurrent `q=laptop` | (502 window under laptop-scale load) | **0.89 s wall**, all 200, 0.46–0.89 s each, total 14,804 | 1.3 s wall |
| browse Laptops (strict, limit 10) | — | **2.01 s**, total 15,872/17,031 stored | — |
| browse Smartphones | — | **0.59 s**, total 1,282/1,408 | — |
| browse Footwear | — | **0.99 s**, total 752/1,151 (was 753 — lip-colour row gone) | — |
| search `q=iPhone 15 case&limit=10` | 5.2 s, total 50 pure cases | **0.24 s**, total 50, all real back-cover cases ₹180–₹989 | — |
| `category=Smartphones&max_price=10000` | total 241, no duplicates | **0.18 s**, total 241, same deduped top-5 (Galaxy M06 5G ₹7,499 w/ variant colours, Vivo Y25, JioPhone Next, Redmi A4 5G, Redmi 9 Activ) | — |
| chat "iPhone 15 case" | 36 s, protectors #1–#3 | **1.21 s**, 50 matching (ranking gap below) | 705 ms cold / 51 ms warm |
| chat "HP nahi chahiye, laptop dikhao under 60000" | 49 s | **11.38 s** (cold distinct recommend), correct result | 4.7 s cold / 246 ms warm |
| chat Samsung good camera ≤₹20k | 5.9 s | **1.31 s**, same 5 phones, camera priority, best overall Galaxy F41 ₹19,999 | — |
| chat Hinglish Samsung camera | 4.3 s | **0.80 s**, hinglish, same 5 phones + camera priority | — |
| chat "Hello" | 0.5 s | **0.19 s**, greeting, 0 products | — |
| Full audit (60 GETs, 0.2 s delay) | completed, P1:0 P2:13 P3:12 PASS:2 | **64.9 s wall** (~12 s of it script delay), same verdicts, no 502/timeout | — |

Cold distinct heavy queries are still the weak spot on Render's
instance (first `q=laptop` 6.85 s > 5 s local cold target; HP-exclusion
chat 11.38 s), but warm/concurrent behaviour is transformed and
nothing errored. Monitor `slow_op`/`slow_request` logs + memory;
a larger Render instance remains the durable fix if cold-chat latency
matters for promotion.

### Functional checks

- **Browse Smartphones**: power banks still gone, but the **Lava A2
  duplicate pair remains at #2/#3** (both ₹1,132, identical truncated
  titles, no `variant_colours`/`variant_count` on either row; strict
  total unchanged at 1,282) — the missing-spec-compatible dedupe fix
  does not appear effective for this pair live.
- **Browse Footwear**: **Lakme lip colour gone** (total 753→752;
  top-5 flip-flops/flats ₹363–₹499, no shoe liners, no makeup).
- **Browse Laptops**: strict total 15,872; cheapest-first still
  obsolete Chromebook/Atom-era machines ₹8,529–₹9,994 (data-level,
  unchanged).
- **Chat "iPhone 15 case"**: improved but **not fixed** — #1 and
  `best_overall` is still a screen protector (Case-Mania tempered
  glass ₹109); real cases now #2–#5 (ZedGear silicone ₹119 =
  `best_value`, WOW IMAGINE back cover ₹129, Prolet ₹139, Fashionury
  ₹141). Search API for the same query returns pure cases, so the
  chat recommend/best-picks path still outranks one protector over
  cases. Criteria correctly `Computer Accessories / Device
  Accessories / q: iphone 15 case`.
- **Chat HP exclusion**: hinglish, `exclude_brands: [HP]`,
  `max_price 60000`, 5 Asus/Acer laptops ≤₹60,000, no HP, best
  overall ASUS Vivobook 15 i7 ₹59,990, best value Acer Aspire Lite
  ₹46,990. ✅
- **Chat Samsung/Hinglish/Hello**: all as PR #7 (camera priority
  captured, no colour duplicates, greeting plain). ✅
- **CORS**: preflight `OPTIONS /api/chat` → **200 with exact ACAO**
  for both `https://shopsmartai-app.vercel.app` and preview
  `https://shopsmartai-9bjr6qpen-sumer7.vercel.app`
  (allow-headers include `X-ShopSmart-Guest`); chat POSTs with
  production Origin also returned exact ACAO. ✅

### Full 27-category audit (`scripts/audit_27_categories.py`, 60/60 GETs, cap 60)

Verdicts **P1: 0, P2: 13, P3: 12, PASS(sample): 2 — identical to
PR #7**. 58×200 + 2×422 (invalid inputs), **no 502, no timeout, no
429**; all 27 price-filter checks passed (0 over cap, monotonic);
0 untested; `Gaming` still missing, `Other` 1,128 stored (888 strict,
was 889) still extra. Small strict-total moves vs PR #7: Footwear
753→752 (lip colour), Fashion Accessories 2,271→2,193, Laptops
15,871→15,872, Other 889→888; Smartphones unchanged 1,282 (Lava pair
still counted twice). Remaining P2s are the same data-quality set
(empty specs in Books/Cameras/Computer Accessories/Other/Other
Electronics/Services/Sports/Toys, stub Automotive/Baby Care/Tools,
Appliances ₹199-fan floor flag, Smartphones raw spec keys).

### Remaining blockers

1. **Chat accessory sub-type ranking (PR #8 scope, still failing)** —
   "iPhone 15 case" chat #1/best-overall is a tempered-glass screen
   protector; cases must lead in chat recommend + best picks as they
   already do in search.
2. **Lava A2 colour-duplicate pair** still occupies Smartphones
   browse #2/#3 with no variant metadata.
3. **Cold distinct-query latency** — 6.85 s first `q=laptop`,
   11.38 s cold HP-exclusion chat on Render (warm ≤0.15 s search,
   ≤1.3 s phone chat). Acceptable vs the prior 36–54 s/502, but
   check Render logs/metrics (incl. the original 18:18–18:20 IST
   window: OOM vs restart) and consider instance size before
   promotion.
4. **Frontend preview (Vercel)** — still not browser-verified
   (protected preview, no Vercel connection; not bypassed). CORS
   allows both known origins.
5. **Catalog repair/re-migration** — stored pollution unchanged
   (`Other` 1,128, `Gaming` absent, empty-spec/stub categories,
   obsolete-laptop browse headliners); manifest/checklist §3.
6. **Retailer authorization** — unchanged (`retailer: null`,
   `purchase_url: null`, price freshness unknown).
7. Checklist items still not run: signed-in E2E, real-device,
   Lighthouse, promptfoo/live Groq eval.

---

## PR #8 remaining-gaps fix pass (2026-12-30, local only — not deployed)

Local worktree only; no push/deploy/DB write. Fixes the two functional
gaps from the PR #8 live verification above, with exact live titles as
fixtures (`tests/test_staging_gaps_pr8_2026_12_30.py`, 14 new tests).

### 1. Chat "iPhone 15 case" led with a screen protector

Root cause: `accessory_subtype` used first-accessory-noun, and the
live #1 title — "Case-Mania® Military-Grade Gorilla Tempered Glass
Screen Protector Compatible for iPhone 15 / iPhone 16 ..." (₹109,
stored Computer Accessories/Device Accessories, brand null) — contains
the word "Case" in the brand prefix, so the protector classified as a
case and subtype ranking never demoted it. Chat value scoring then
promoted the cheap protector to #1/Best Overall; search looked pure
only because relevance scoring (contiguous model phrase) buried it
below real cases. The accessory pool also admitted it for a case
query because the title contains a case/cover word (the brand).

Fixes (`backend/identity.py`, `backend/master.py`,
`backend/best_picks.py`, `backend/product_search.py`):

- Subtype classifier: accessory nouns inside a leading hyphenated
  brand compound (Case-Mania, Cover-King) or a leading two-word brand
  ("Case Mania Tempered Glass ...") are not the product noun;
  "case-friendly" is protector marketing; a specific protector phrase
  (tempered glass, screen/lens protector/guard, glass protector)
  beats a generic case/cover mention unless the title is a case
  bundle ("Case Cover with Tempered Glass", "Back Cover + Screen
  Protector", combo). A charger case is a case, not a charger.
- Exact sub-type filtering end-to-end: when exact rows exist in the
  budget/brand-filtered pool, other sub-types are dropped from the
  shared light pool (search, chat recommend, count, facets), the
  legacy `search_catalog`, and best-pick eligibility — not merely
  ranked lower. A protector surfaces for a case query only when no
  exact case is recorded, and then the card label and best-pick
  unknowns say so honestly ("Not a case/cover: this is a screen/lens
  protector, shown because no exact case/cover match is recorded").
  A protector query ("iPhone 15 screen protector", also lens
  protector now parses) still returns protectors.
- Live-like fixture (Case-Mania ₹109 + ZedGear ₹119/WOW ₹129/Prolet
  ₹139/Fashionury ₹141 exact titles): chat products are the 4 real
  cases only, `matching_count` 4, Best Overall/Value are cases;
  search API total 4 (was 50 incl. protectors), no protector;
  "iPhone 16 case" (only the Case-Mania protector recorded) shows it
  with the honest mismatch label.

### 2. Lava A2 duplicate pair in Smartphones browse

Root cause: the exact live titles are identical except
"... | 9 Regional Languages - Dark Blue" vs "... | and 9 Regional
Languages - Blue" (both ₹1,132, brand Lava, product_type
Smartphones). Colour stripping worked; the stray connector "and"
split the variant key. Specs were not the cause in browse (strict
browse dedupes light rows with no spec signature), but two adjacent
splitters were fixed anyway: recorded spec formats "4" vs "4 GB" vs
"4.0" no longer conflict, and generic-descriptor title differences
("Lava A2 Smartphone Dark Blue" vs "Lava A2 Mobile Phone Blue") merge
only with same category, a model token, compatible brand/specs and a
near-identical price (different model/bundle price/brand/conflicting
specs never merge). Colour vocabulary gained royal/electric/baby/
powder/deep blue, compound darkblue/lightblue/navyblue/skyblue, and
transparent/clear finishes. `variant_key` drops connector stopwords.

Fixture: exact live pair collapses to one browse slot with
`variant_colours [Dark Blue, Blue]`, `variant_count 2`, and the
strict browse total decrements (fixture total 3 rows → 2 slots; live
expectation 1,282 → 1,281, to confirm after deploy).

### 3. Cold HP chat (11.38 s live) — cache-key canonicalization

Safe, measured, no ranking change: pool/sorted/browse/facet/count/
recommend cache keys now canonicalize semantically identical criteria
(q casing/whitespace, currency case, integral float budgets,
brand-list order/casing, nested dict order, empty filters, omitted
vs explicit `sort=recommended`, duplicated priorities, exclude-set
order; `f['priorities']` dropped from the recommend key as
`_rank_uncached` never reads it). A repeat HP-exclusion recommend
with 60000.0/`hp`/explicit sort is a cache hit (rank entries
unchanged, identical results — asserted in tests). A genuinely cold
distinct query still pays the scan; no warm-up or prefilter risk was
taken. `scripts/perf_profile.py` (17k-laptop synthetic) shows no
regression: q=laptop cold 1,640 ms/warm 3 ms, strict Laptops browse
cold 1,278 ms, HP-exclusion chat cold 5,305 ms/warm 241 ms,
iPhone-case chat cold 625 ms, 5 concurrent q=laptop 1,601 ms wall.

Tests: backend 254 passed / 1 pre-existing `numpy` failure /
1 skipped → **268 passed / same 1 failed** (14 new; e2e collection
empty in this env). Frontend 17 passed (unchanged).

Re-verify after next staging deploy: chat "iPhone 15 case" (cases
only, Best Overall/Value cases, matching count = exact cases),
search `q=iPhone 15 case` total, chat "iPhone 15 screen protector",
browse Smartphones (Lava A2 one slot with variant colours, strict
total 1,281), HP-exclusion chat cold + repeat timing, full audit.

---

## Frontend staging preview — Vercel verification (2026-12-30, ~18:57–19:00 IST)

Verdict: **PREVIEW SERVES, BUT IS NOT THE PR #8 FRONTEND AND IS NOT
GIT-DEPLOYED** — the protected preview loads and its relative API calls
reach the current staging backend, but the newest preview deployment
predates the PR #6/#7/#8 merges, no deployment carries git metadata, and
the deployed HTML/assets lack the canonical/OG/robots/sitemap work that
exists in the local worktree. Read-only Vercel connector inspection only
(`list_teams`, `list_projects`, `get_project`, `list_deployments`,
`get_deployment`, `list_deployment_events`, `list_deployment_files`,
`list_project_domains`, `list_project_custom_environments`,
`filter_project_envs` names-only, `web_fetch_vercel_url`); no deploy,
settings, env, domain or protection changes; no share link created via
`get_access_to_vercel_url`; protection not bypassed (unauthenticated
preview request still 302s to Vercel SSO with `X-Robots-Tag: noindex`).

### Project

| Field | Value |
|---|---|
| Team | `Sumer` (`sumer7`, Hobby), the only team |
| Project | `shopsmartai-app` (`prj_pR1Z03ze52aaLoDUR4Hf2OSlIHAC`), created 2026-12-26 |
| Framework / Node | `vite` / `26.x` |
| Domains | `shopsmartai-app.vercel.app` (verified, production), `shopsmartai-app-sumer7.vercel.app` |
| Protection | SSO protection enabled, `all_except_custom_domains`; password protection off |
| Root directory / git repo / production branch | **Not returned by `get_project`** (trimmed response: no rootDirectory, git link or production-branch fields). Deployment file lists show a CLI-style upload of the frontend folder only (production: `src/app.js`, `src/index.html`, …; latest preview: nested `src/src/…` incl. `src/src/vercel.json` and `src/src/.env.production`), build entrypoint `.`. **Every deployment's `meta` is `{}` — no commit SHA, branch or PR is recorded for any deployment**, so no deployment can be tied to `4243863` / PR #8 or to `shopsmart-v4-advisor`. |
| Custom environments | None |

### Deployments (12 total: 8 preview, 4 production)

| Deployment | Target | State | Created (IST) | URL |
|---|---|---|---|---|
| `dpl_34nfqZbePZsoHsWXFFqeojnn6GyL` | preview (latest) | READY | 2026-12-30 13:34 | `shopsmartai-b7i4mc0t1-sumer7.vercel.app` |
| `dpl_8pxQWUz5Q2ttzJ5yK75J4qN6Jzge` | preview (named in brief) | READY | 2026-12-30 02:51 | `shopsmartai-9bjr6qpen-sumer7.vercel.app` |
| `dpl_4Ch3Lngvr51PPWqqEwEb7f89jER7` | preview | READY | 2026-12-30 02:49 | `shopsmartai-exfj0hf16-sumer7.vercel.app` |
| `dpl_GD3FVPu8nVcYcP7VkpLAzehdhFFq` | preview | READY | 2026-12-29 21:22 | `shopsmartai-41hoggdqy-sumer7.vercel.app` |
| `dpl_5c4JgKSmS7sQQLRYAi7hyfTUrJCF` | preview | READY | 2026-12-29 14:52 | `shopsmartai-7dnr0pvz1-sumer7.vercel.app` |
| `dpl_C8M9eaPijGhMDaaRbhzjiDBUQnc4` | preview | **ERROR** `missing_lock_file` | 2026-12-29 14:51 | `shopsmartai-lqukptrbg-sumer7.vercel.app` |
| `dpl_8fGFyNTkGTvkWbyNAtkEqoADpMss` | preview | **ERROR** `missing_lock_file` | 2026-12-29 14:48 | `shopsmartai-2hwlv81rl-sumer7.vercel.app` |
| `dpl_GyKXQwSrvTgMpbiU3791kCLpGdF3` | preview | READY | 2026-12-29 14:04 | `shopsmartai-vum5xrp0x-sumer7.vercel.app` |
| `dpl_H8VbUKDLnWyEVcvqqJjvYXqiyGuz` | **production (current)** | READY | 2026-12-28 04:40 | `shopsmartai-l2zjuo6oz-sumer7.vercel.app` → `shopsmartai-app.vercel.app` |
| `dpl_9N9UTJhyhNJLSMw6LUPt1s4xQeP5` | production | READY | 2026-12-27 23:37 | `shopsmartai-62aicxleh-sumer7.vercel.app` |
| `dpl_GuFaDRYpddkXy5bB4hY51dXoqf7e` | production | READY | 2026-12-26 17:15 | `shopsmartai-d2g84y4bt-sumer7.vercel.app` |
| `dpl_AFDyD8RPn7Hc9UtNKTcJ7QV2jKyR` | production | READY | 2026-12-26 16:52 | `shopsmartai-na9ipc3od-sumer7.vercel.app` |

Build errors: the two ERROR previews (2026-12-29) both failed at
`npm ci` — `missing_lock_file` / "Error while parsing config file:
package-lock.json" (Vercel CLI 69.8.0), superseded minutes later by a
READY preview. Latest preview build (CLI 69.10.0) installed cleanly
(75 packages, 0 vulnerabilities) and went READY in ~21 s. **No deployment
exists after 2026-12-30 13:34 IST** — i.e. nothing was deployed for the
~17:22 PR #6 merge or the PR #7/#8 merges; frontend deploys are manual
CLI uploads, not branch-triggered.

### Preview content verification (via `web_fetch_vercel_url`, authorized)

Both the named preview (`9bjr6qpen`, 02:51) and latest preview
(`b7i4mc0t1`, 13:34) return 200 with identical HTML (8,554 bytes; only
the JS bundle hash differs: `index-Da7tMrzn.js` vs `index-BLS8GvuU.js`,
same `index-DzjmZY03.css`):

- Title ✅ `ShopSmart AI — Shop with confidence`; meta description,
  viewport, theme-color `#101816`, favicon/apple-touch-icon present.
- **Missing vs local `frontend/index.html`: canonical link, robots meta,
  all Open Graph tags, all Twitter tags, JSON-LD** — none present in
  either preview (or production). The SEO/meta work in the worktree has
  never been deployed.
- Assets ✅ JS (78.8 KB) and CSS (44.1 KB) and `/shopsmart.svg` all 200.
- `/robots.txt` **404**, `/sitemap.xml` **404** on both previews and on
  production (deployed `public/` contains only icons + svg; local
  `robots.txt`/`sitemap.xml`/`404.html` are undeployed). Unknown path
  returns Vercel's plain `404 NOT_FOUND`, not a custom 404 page.
- API wiring ✅ (by behaviour): preview JS bundle contains **no backend
  hostname** (relative `/api/…` calls), yet `GET /health` and
  `GET /api/categories` on the preview origin return 200 JSON from the
  staging backend — `/health` includes the PR #8 `cache` field and
  catalog 45,650 — so the deployed `vercel.json` must rewrite
  `/api/*` + `/health` to staging (file contents not read; that needs
  separate approval). Production by contrast: JS bundle embeds the
  production Render backend hostname, and `/health` on the production
  origin 404s (no rewrite). Preview HTML is newer than production
  (8,554 vs 5,614 bytes; motion/ambient markup, theme `#101816` vs
  `#101214`) but still pre-dates today's merges.
- Security headers: not visible through the connector fetch (no headers
  returned). Production (public, checked directly) sends only HSTS from
  Vercel — **no CSP, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy` or `Permissions-Policy`** — because the production
  deployment's file list contains no `vercel.json`; the header config in
  local `frontend/vercel.json` is undeployed to production (it is present
  in the latest preview upload, so preview likely sends them, unverified
  behind SSO).

### Environment variables (names only, values not read/reported)

| Name | Environment | Notes |
|---|---|---|
| `VITE_API_BASE` | **production only** | The sole env var on the project. **No preview/development value exists** — preview builds get no `VITE_API_BASE`, which is why the preview bundle uses relative API paths and depends entirely on the deployed `vercel.json` rewrite to reach staging. If that rewrite is lost in a future manual upload, preview chat/catalog will 404. |

### Blockers for frontend E2E / promotion

1. **No git-connected deploys**: merges to `shopsmart-v4-advisor`
   (incl. PR #8 `4243863`) produce no Vercel deployment; latest preview
   is 2026-12-30 13:34 IST, production is 2026-12-28. Connect the repo
   (root directory `frontend`, production branch decided explicitly) or
   keep manual CLI deploys but record the commit per deploy — currently
   provenance is unknowable (`meta: {}` everywhere).
2. **Undeployed frontend work**: canonical/OG/Twitter/JSON-LD/robots
   meta, `robots.txt`, `sitemap.xml`, custom `404.html`, and (for
   production) the `vercel.json` security headers exist locally but in
   no deployment. A fresh deploy is required before SEO/header checks
   can pass; verify headers on the preview after deploy (needs an
   authenticated browser session — connector fetch returns no headers).
3. **Preview API base is implicit**: add a preview-scoped
   `VITE_API_BASE` pointing at staging (or commit the rewrite into the
   repo's `frontend/vercel.json` — the local copy currently has headers
   only, no rewrites, so a deploy from the repo as-is would break
   preview API calls). Decide one mechanism and commit it.
4. **E2E still not run**: this pass verified HTML/assets/API-rewrite
   only. Signed-in/guest chat in a real browser against the preview,
   Lighthouse, and real-device checks remain open (SSO protection means
   E2E needs a logged-in Vercel session or a share link).
5. Nested `src/src/` upload layout in the latest preview suggests
   deploys are run from a parent folder; standardize the deploy root to
   `frontend/` to avoid lockfile/root mistakes like the 2026-12-29
   `missing_lock_file` failures.

---

## PR #9 live verification — case ranking + Lava dedupe (2026-12-30, ~19:09–19:17 IST)

Verdict: **LIVE — both PR #9 fixes verify; no functional regression found
in this pass. Still NOT fully promotion-ready** for the pre-existing
reasons below (cold laptop-chat latency, frontend preview provenance,
stored-catalog repair, retailer authorization). Deploy was triggered via
Render deploy hook at ~19:09 IST (merge `1217f85`, per coordinator brief);
the new build was confirmed live by 19:15:36 IST. Read-only probes only:
86 GET attempts (74 returned a status; 12 health/search reads were
truncated client-side by `urllib` — `IncompleteRead`/
`RemoteDisconnected`, the known proxy/chunked-body issue the audit script
already works around with `requests` — and were re-checked with
`requests`), **4 guest chat POSTs, 3 CORS preflights (OPTIONS)**. No 429,
no 502 status, no writes/deploys/pushes. Production untouched.

### Deploy poll / warm-up (19:10:10–19:15:27 IST)

`GET /health` polled every ~25 s for ~5 min: every status-bearing poll
returned **200** (9 of 13; 4 client-truncated reads, no 502/503 status
observed), `catalog_count 45650`, `assistant_version 0.7.6`, Neon
PostgreSQL, groq/auth configured, web_search not configured,
`v3_schema_ready`/`master_catalog_ready` true. The `cache` field showed
startup warm-up already populated on the first poll
(`browse_entries 3, facet_entries 3, pool_entries 0`) and later
`pool_entries 1, pool_rows 50, browse_entries 4, sorted_entries 1` after
the case-search probes. Because the early discriminator reads were
client-truncated, the exact swap minute cannot be pinned from outside;
the discriminators below passed on the first `requests`-based check at
19:15:36 IST, so PR #9 was live by then (~6.5 min after the hook).

Security headers on `/health` (and preflight/chat responses): CSP
`default-src 'none'; frame-ancestors 'none'`,
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, HSTS
`max-age=31536000; includeSubDomains`,
`Permissions-Policy: camera=(), microphone=(), geolocation()`.
No `Cache-Control` on `/health`; chat and preflight responses carry
`Cache-Control: no-store`.

### Evidence (before = PR #8 live ~18:50 IST; after = PR #9 live)

| Check | Before (PR #8) | After (PR #9) | Pass? |
|---|---|---|---|
| Chat "iPhone 15 case" (1.23 s) | 50 matching; #1 + Best Overall = Case-Mania tempered-glass screen protector ₹109; cases #2–#5 | **42 matching; top-5 all real cases** (ZedGear silicone ₹119, WOW IMAGINE back cover ₹129, Prolet ₹139, Fashionury ₹141, Solimo back cover ₹149); **Best Overall = ZedGear case ₹119, Best Value = WOW IMAGINE case ₹129**; no protector anywhere in top-5/picks | ✅ |
| Search `q=iPhone 15 case&limit=10` (0.47 s) | Total 50 (incl. protectors in pool) | **Total 42 = exact cases only**; top-10 all back-cover cases (TheGiftKart/EGOTUDE/Spigen/Zapcase, ₹180–₹989), no protector, no phone | ✅ |
| Protector query still works | — | Search `q=iPhone 15 screen protector` (0.69 s) total **20**, all protectors (tempered glass/screen/lens); chat same query (0.98 s) matching 20, top-5 all ₹109 protectors incl. Case-Mania at #4, Best Overall lens protector, Best Value screen protector. ⚠️ Lens protectors mix into a *screen*-protector query (#1 in both) — protectors return, sub-type split is coarse | ✅ (nuance noted) |
| Browse Smartphones (0.42 s) | Total 1,282; Lava A2 Dark Blue/Blue duplicate pair at #2/#3, no variant metadata | **Total 1,281** (expected); **Lava A2 one slot at #2, ₹1,132, `variant_colours [Dark Blue, Blue]`, `variant_count 2`**; #1 Lava A3 ₹1,099, #3 Lava A3 Torch ₹1,209, #4 Nokia 105 Plus ₹1,299 | ✅ |
| Search `q=laptop&limit=5` | 6.85 s cold / 0.15 s warm, total 14,804 | **7.84 s** (cold distinct), total **14,801**, same real-laptop top-5 (Yoga Slim 7 ₹109,990 … Vivobook 15 ₹33,990); audit's later laptop probe also 200/total 14,801 | ⚠️ correct, cold-slow |
| Chat "HP nahi chahiye, laptop dikhao under 60000" | 11.38 s cold, correct | **13.70 s** cold distinct, correct: hinglish, `exclude_brands [HP]`, "Not HP" chip, 5 Asus/Acer ≤₹60,000, no HP, Best Overall ASUS Vivobook 15 i7 ₹59,990, Best Value Acer Aspire Lite ₹46,990 | ⚠️ correct, cold-slow |
| Chat Samsung good camera ≤₹20k, not refurbished (1.99 s) | Same 5 phones, camera priority, Best Overall Galaxy F41 ₹19,999 | Unchanged: matching 82, `priorities [camera]`, "Camera priority" chip, 5 distinct Samsung ≤₹20,000 (F41 ₹19,999, M34 5G ₹16,999, M32 Prime ₹14,859, M32 ₹14,490, M33 5G ₹19,499), Best Overall F41, Best Value Galaxy M32 ₹14,490, condition honestly `unknown` | ✅ |
| CORS | Preflight 200 + exact ACAO for prod + preview origins; evil 400 | Identical: preflight `OPTIONS /api/chat` 200 with exact `Access-Control-Allow-Origin` for `https://shopsmartai-app.vercel.app` and `https://shopsmartai-9bjr6qpen-sumer7.vercel.app` (allow-headers include `X-ShopSmart-Guest`); `https://evil.example.com` → 400 "Disallowed CORS origin", no ACAO; `/health` GET and all 4 chat POSTs with prod Origin returned exact ACAO | ✅ |

### Full 27-category audit (`scripts/audit_27_categories.py`, 60/60 GETs, cap 60)

66.4 s wall; 58×200 + 2×422 (invalid inputs), **no 502/timeout/429**;
0 untested; all 27 price-filter checks passed. Verdicts **P1: 0, P2: 13,
P3: 12, PASS(sample): 2 — identical counts to PR #7/#8**. Smartphones
strict total 1,282 → **1,281** (Lava dedupe) but stays P2 on raw
snake_case spec keys; other strict-total dedupe moves: Clothing 4,347,
Fashion Accessories 2,190, Groceries 3,370, Other 886 (stored 1,128,
`Gaming` still missing/`Other` extra). Global probes: `q=laptop` total
14,801 real laptops; `q=iPhone 13` total 10, phones first;
`Smartphones&max_price=10000` total 240 (was 241), deduped real phones.
Remaining P2s are the same stored-data set (empty specs in
Books/Cameras/Computer Accessories/Other/Other Electronics/Services/
Sports/Toys, stub Automotive/Baby Care/Tools, Appliances ₹199-fan floor
flag, Smartphones raw spec keys).

### Remaining blockers

1. **Cold distinct-query latency (unchanged)** — first `q=laptop`
   7.84 s, cold HP-exclusion chat 13.70 s on Render (warm/accessory/
   phone paths 0.42–1.99 s; no 502/429). Check Render logs/metrics
   (incl. the original 18:18–18:20 IST window) and consider instance
   size before promotion.
2. **Frontend preview (Vercel)** — still not the current frontend and
   not git-deployed (see previous section: latest preview 13:34 IST,
   no git metadata, SEO/robots/sitemap undeployed, preview
   `VITE_API_BASE` missing). Backend CORS now allows both known
   origins; a fresh frontend deploy + browser E2E is still required.
3. **Catalog repair/re-migration** — stored pollution unchanged
   (`Other` 1,128, `Gaming` absent, empty-spec/stub categories,
   obsolete-laptop browse headliners, raw spec keys); query-time
   guards/dedupe are working but are not the durable cleanup
   (manifest/checklist §3).
4. **Retailer authorization** — unchanged (`retailer: null`,
   `purchase_url: null`, price freshness unknown on live picks).
5. Minor: lens protectors rank inside "screen protector" results
   (protector sub-type granularity); checklist items still not run:
   signed-in E2E, real-device, Lighthouse, promptfoo/live Groq eval.

---

## Frontend preview redeploy — current worktree (2026-12-30, ~19:20 IST)

Verdict: **PREVIEW LIVE AND VERIFIED (HTTP level); production untouched.**
A fresh Vercel **preview** deployment of the current local frontend
worktree was created via the Vercel connector (`upload_file` ×17 +
`create_deployment`, `target` omitted = preview) and verified through
`web_fetch_vercel_url` (authorized; preview remains SSO-protected,
`X-Robots-Tag: noindex` on every response). No production deploy, push,
env/settings/protection change, or purchase.

| Field | Value |
|---|---|
| Deployment | `dpl_52apyQ74MWnwcp2AHnwkfAFfFGBM`, READY in ~8 s |
| Preview URL | `https://shopsmartai-4mc0qy5ev-sumer7.vercel.app` (SSO-protected) |
| Target | `null` (preview); production still `dpl_H8VbUKDLnWyEVcvqqJjvYXqiyGuz` (2026-12-28), re-checked live: prod `/robots.txt` still 404, HTML unchanged |
| Provenance | Local worktree `~/workspace/ShopSmartAI-v4-fix/frontend` at git HEAD `258fe84d89c869ca82f93e3fa1fd7895c8bd1360` (branch `fix/audit-gaps-v4`) **plus uncommitted frontend changes** — i.e. not a git deployment and not tied to a merged commit. `meta`/`gitMetadata` were sent with the create call but Vercel returned `meta: {}` again, so this table is the provenance record. Uploaded exactly 17 files with `frontend/` as root (no nested `src/src/`, no `.env*`, no `dist/`/`node_modules/`): `app.js icons.js index.html package.json package-lock.json shopping-ui.js style.css vite.config.js vercel.json scripts/brand.mjs public/{404.html,apple-touch-icon.png,favicon-32x32.png,favicon.ico,robots.txt,shopsmart.svg,sitemap.xml}` |

### `frontend/vercel.json` API rewrite (env-safe design)

Previously headers-only, so a repo deploy would have broken preview API
calls (preview has no `VITE_API_BASE`; `frontend/app.js` uses
`API_BASE = VITE_API_BASE || ''`, i.e. relative paths). Now committed in
the worktree (unpushed):

- Rewrites `/api/:path*` and `/health` →
  `https://shopsmartai-v4-staging.onrender.com/...`, each guarded by
  `missing: [{type: host, value: shopsmartai-app.vercel.app},
  {type: host, value: shopsmartai-app-sumer7.vercel.app}]`.
- Why production cannot break: (1) production builds embed the absolute
  production `VITE_API_BASE` (production-only env var), so production
  browsers never call relative `/api/...` at all; (2) even if that env
  var were lost, the `missing` host guard disables the staging rewrite
  on both production domains — production would fail loudly (404)
  instead of silently talking to the staging backend. Preview/dev hosts
  get the staging rewrite. If a custom production domain is added later,
  add it to both `missing` lists (regression test
  `preview API rewrite to staging, never on production hosts` in
  `frontend/tests/frontend-guards.test.mjs` pins the current lists).
- Because preview API calls are same-origin through the rewrite, the new
  preview origin does **not** need adding to Render `FRONTEND_ORIGINS`
  for catalog/chat (that remains needed only for direct cross-origin
  calls).
- Local: `npm run check` ✅, `npm test` **18/18** (was 17, +1 rewrite
  guard test), `npm run build` ✅ (dist contains 404/robots/sitemap;
  bundle contains no backend hostname — relative API as designed).

### Preview verification (via `web_fetch_vercel_url`, ~19:20 IST)

| Check | Result |
|---|---|
| `GET /` | 200, 9,533 bytes; title `ShopSmart AI — Shop with confidence`, meta description, **canonical, robots meta, OG (type/site_name/title/description/url/image), Twitter card, JSON-LD all present** (all absent in the 13:34 preview and in production) |
| JS/CSS assets | `/assets/index-DCgsWy2b.js` 200 (90,845 B), `/assets/index-BXA8iejv.css` 200 (45,175 B), both `Cache-Control: public, max-age=31536000, immutable`; bundle contains no `onrender` hostname (relative API) |
| `/robots.txt`, `/sitemap.xml` | 200 with expected content (were 404 on every prior deployment) |
| Unknown path | **404 with custom `404.html`** ("Page not found — ShopSmart AI"), not Vercel plain `404 NOT_FOUND` |
| Security headers on `/` | CSP `default-src 'self'; script-src 'self'; … frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), geolocation=(), payment=()`, HSTS (Vercel), `Cache-Control: public, max-age=0, must-revalidate` — previously unverifiable/absent |
| `GET /health` via preview | 200 from staging backend through the new rewrite (Render/uvicorn origin headers): `status ok`, Neon PostgreSQL, `catalog_count 45650`, `assistant_version 0.7.6`, PR #8 `cache` field present |
| `GET /api/categories` via preview | 200, 27 categories, counts sum 45,650 |

### Remaining frontend blockers

1. **Browser E2E still not run** — this pass is HTTP-level via the
   connector fetch (GET only): guest/signed-in chat POST through the
   rewrite, Lighthouse, and real-device checks need a logged-in browser
   session on the preview URL above.
2. **Provenance/git deploys** — still manual uploads with `meta: {}`;
   the deployed frontend includes uncommitted worktree changes on top of
   `258fe84`. Land the frontend work via PR (incl. `frontend/vercel.json`
   + the new test) and connect the repo (root `frontend/`) or record
   commit+dirty state per deploy as done here.
3. **Promotion** — production still serves the 2026-12-28 build without
   SEO/meta/robots/sitemap/404/security headers; promoting this preview
   (or a production deploy of the same tree) is a separate, explicitly
   approved step. Before promoting, confirm production `VITE_API_BASE`
   still points at the production backend (the host guard is the
   backstop, not the mechanism).

---

## PR #11 live verification — cold latency + protector granularity (2026-12-30, ~19:33–19:37 IST)

Verdict: **LIVE — protector granularity fixed exactly; laptop search
cold-start effectively solved by warm-up; cold *distinct* laptop chat
improved but still slow (6–9 s). NOT fully promotion-ready** for that
latency plus the pre-existing blockers below. Read-only probes only:
**68 staging GETs** (8 manual + 60/60 audit script, cap 60), **8 guest
chat POSTs** (6 checks + HP/Dell warm repeats), **3 CORS preflights
(OPTIONS)**, plus Render API deploy polling. No 429/502/timeout, no
deploy/push/DB write by this verification. Production untouched.

### Deploy timeline (Render API, `render.py deploys`)

| Time (IST) | Observation |
|---|---|
| 19:32:51 | Merge commit `0d4d5d3` ("Merge PR #11: cold latency and manifest (staging)") created |
| 19:32:53 | Deploy `dep-dcqgu3cs728c73abil7g` created, trigger `new_commit` (auto-deploy), `build_in_progress` on first poll |
| 19:33:37 | Deploy `finishedAt`; status **`live`** (previous PR #10 `e5d5725` deactivated at the same instant) |
| 19:35:25 | First probe: `GET /health` 200 in 0.59 s — `status ok`, Neon PostgreSQL, `catalog_count 45650`, `assistant_version 0.7.6`, groq/auth configured, web_search not configured, `v3_schema_ready`/`master_catalog_ready` true, full security header set (CSP `default-src 'none'; frame-ancestors 'none'`, nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, HSTS, Permissions-Policy). `cache` already warm: `pool_entries 2, pool_rows 32744, browse_entries 3, facet_entries 2, sorted_entries 1, rank_entries 1` |

### Timing / correctness (before = PR #9 live ~19:15 IST; local ref per brief)

| Check | Before | After (PR #11 live) | Pass? |
|---|---|---|---|
| Search `q=laptop&limit=5` first | **7.84 s** cold, total 14,801 | **0.29 s**, total **14,801**, same real-laptop top-5 (Yoga Slim 7 ₹109,990, Primebook 2 Neo ₹14,990, Vivobook 14 ₹47,990, Acer Nitro V 15 ₹68,990, Vivobook 15 ₹33,990). Note: ~1.8 min after go-live with warm-up caches already populated (`pool_rows 32744`), so this is first-probe-after-warm-up, not a bare cold instance | ✅ |
| `q=laptop` warm repeat | 0.15 s (PR #8) | **0.12 s**, identical total/top-5 | ✅ |
| Chat "HP nahi chahiye, laptop dikhao under 60000" (cold distinct) | **13.70 s** (local after-fix ref 3.27 s) | **8.88 s**, correct: hinglish, `intents [search, brand_exclusion]`, `exclude_brands [HP]`, `max_price 60000`, matching 6,943, 5 Asus/Acer ≤₹60,000, no HP, Best Overall ASUS Vivobook 15 i7 ₹59,990, Best Value Acer Aspire Lite ₹46,990. Warm repeat **1.54 s**, same brands | ⚠️ correct, ~35% faster, still ≫ local |
| Chat "Dell laptop under 70000 dikhao" (distinct) | — | **6.19 s**, correct: hinglish, `brand Dell`, `max_price 70000`, matching 1,391, 5/5 Dell ≤₹70,000 (Inspiron 3530 i7 ₹66,990 … Dell 15 i3 ₹39,490), Best Overall Inspiron 3530 ₹66,990, Best Value Dell 14 5440 ₹34,490. Warm repeat **1.23 s** | ⚠️ correct, cold-distinct slow |
| Chat "Best Samsung phone under 20000 with good camera, not refurbished" | 1.99 s, matching 82 | **3.09 s**, unchanged result: matching 82, `priorities [camera]`, `exclude_condition refurbished`, 5 distinct Samsung ≤₹20,000 (F41 ₹19,999, M34 5G ₹16,999, M32 Prime ₹14,859, M32 ₹14,490, M33 5G ₹19,499), Best Overall F41, Best Value M32 | ✅ (slower than PR #9 run; single sample) |
| Search `q=iPhone 15 case&limit=10` | Total 42, pure cases, 0.47 s | **0.24 s, total 42**, top-10 all real back-cover cases (TheGiftKart/EGOTUDE/Spigen/Zapcase ₹180–₹989), no protector/phone | ✅ |
| Chat "iPhone 15 case" | 42 matching, cases top-5, BO case | **1.31 s**, matching 42, top-5 all cases (ZedGear ₹119, WOW IMAGINE ₹129, Prolet ₹139, Fashionury ₹141, Solimo ₹149), Best Overall ZedGear case, Best Value WOW IMAGINE case | ✅ |
| Search `q=iPhone 15 screen protector&limit=10` | Total 20, lens protectors mixed in (#1 lens) | **0.20 s, total 18**, top-10 **all screen protectors** (ESR/Spigen/BATCHONE/POPIO tempered glass/screen guard), **no lens protector** | ✅ exact |
| Chat "iPhone 15 screen protector" | Matching 20, lens in top-5/BO | **0.80 s**, matching **18**, top-5 all screen protectors (Solimo ₹109, Case-Mania ₹109, BATCHONE ₹159, OpenTech ₹239 ×2), Best Overall + Best Value both screen protectors | ✅ exact |
| Search `q=iPhone 15 camera lens protector&limit=10` | (part of the mixed 20) | **0.32 s, total 6**: 5 pure lens protectors + #3 Spigen bundle ("Tempered Glass Screen Guard … + Camera Lens Protector" ₹699) — bundle nuance only, no pure screen protector | ✅ mostly |
| Chat "iPhone 15 camera lens protector" | — | **0.59 s**, matching 6, top-5 **all pure lens protectors** (CELLMASTER ₹223, POPIO ₹226, Solimo ₹109 ×2, ZedGear ₹109; bundle excluded from top-5), Best Overall CELLMASTER lens, Best Value POPIO lens (₹226 > BO ₹223 — value ordering oddity, both exact sub-type) | ✅ exact |
| Browse Smartphones (Lava) | Total 1,281, Lava A2 one slot w/ variants | **0.20 s, total 1,281**: #1 Lava A3 ₹1,099, **#2 Lava A2 ₹1,132 one slot, `variant_colours [Dark Blue, Blue]`, `variant_count 2`**, #3 Lava A3 Torch ₹1,209, #4 Nokia 105 Plus ₹1,299 | ✅ |
| CORS | Prod+preview 200 exact ACAO, evil 400 | Identical: preflight `OPTIONS /api/chat` **200 + exact `Access-Control-Allow-Origin`** for `https://shopsmartai-app.vercel.app` and `https://shopsmartai-9bjr6qpen-sumer7.vercel.app` (allow-headers include `X-ShopSmart-Guest`); `https://evil.example.com` → **400**, no ACAO; chat POSTs + `/health` with prod Origin returned exact ACAO | ✅ |

### Full 27-category audit (`scripts/audit_27_categories.py`, 60/60 GETs, cap 60)

69.8 s wall; 58×200 + 2×422 (invalid inputs), **no 502/timeout/429**;
0 untested; all 27 price-filter checks passed (0 over cap, monotonic).
Verdicts **P1: 0, P2: 13, P3: 12, PASS(sample): 2 — identical to
PR #7/#8/#9**. Strict totals unchanged (Smartphones 1,281/1,408,
Laptops 15,872/17,031, Clothing 4,347, Other 886/1,128 stored,
`Gaming` still missing/`Other` extra). Global probes: `q=laptop`
total 14,801 real laptops; `q=iPhone 13` total 10, phones first;
`Smartphones&max_price=10000` total 240, deduped real phones.
Remaining P2s are the same stored-data set (empty specs in
Books/Cameras/Computer Accessories/Other/Other Electronics/Services/
Sports/Toys, stub Automotive/Baby Care/Tools, Appliances ₹199-fan
floor flag, Smartphones raw spec keys).

### Remaining blockers

1. **Cold distinct laptop-chat latency (improved, not resolved)** —
   HP-exclusion 13.70 s → **8.88 s**, distinct Dell **6.19 s** (warm
   repeats 1.54/1.23 s; laptop search first/warm 0.29/0.12 s thanks to
   warm-up). Still well above the 3.27 s local HP reference — Render
   instance CPU/Neon latency on uncached distinct recommend paths.
   Check `slow_op`/`slow_request` logs + memory; larger instance or
   broader pre-warming of common distinct criteria is the durable fix.
2. **Frontend preview (Vercel)** — preview redeploy verified at HTTP
   level (previous section), but browser E2E (guest/signed-in chat,
   Lighthouse, real-device) still not run; frontend provenance is a
   manual upload, not a git deployment.
3. **Catalog repair/re-migration** — stored pollution unchanged
   (`Other` 1,128, `Gaming` absent, empty-spec/stub categories,
   obsolete-laptop browse headliners, raw spec keys); PR #11's
   manifest dry-run still needs snapshot/backup + approved apply
   before any DB write (none made here).
4. **Retailer authorization** — unchanged (`retailer: null`,
   `purchase_url: null`, price freshness unknown).
5. Minor: Spigen screen+lens bundle ranks #3 in lens-protector
   *search* (excluded from chat top-5); lens Best Value (₹226) priced
   above Best Overall (₹223); Samsung chat single-sample 3.09 s vs
   1.99 s on PR #9. Checklist items still not run: signed-in E2E,
   real-device, Lighthouse, promptfoo/live Groq eval.

## Cold-chat TTL + caching pass — local only, not deployed (2026-12-30)

User decision: stay on the **free Render instance, no paid upgrade**.
This pass is local worktree only (no push/deploy/DB write); live
numbers above (HP cold distinct 8.88 s, Dell distinct 6.19 s,
prewarmed `q=laptop` 0.29 s) are the baseline it targets. Root
causes: pool cache TTL was 180 s, so startup prewarm expired ~3 min
after deploy; and one distinct chat ran ~4 uncached Python passes
over thousands of rows (slider facets, strict count, recommend
scoring, refinement facets), re-deriving brand/budget scopes and
re-classifying identity per pass on a single worker.

Changes (all in-process, no schema/DB change):

1. **TTLs**: pool/browse/facet/count/sorted 1800 s, recommend/rank
   900 s (was pool/count/sorted 180 s, browse/facet 600 s, rank
   300 s), all env-configurable (`SHOPSMART_POOL_TTL_S`,
   `SHOPSMART_CACHE_TTL_S`, `SHOPSMART_RANK_TTL_S`,
   `SHOPSMART_COUNT_TTL_S` defaulting to the pool TTL). The catalog
   is a static historical archive; every in-process write
   (migrate, import, evidence import, review ingest/refresh, legacy
   catalog ingest, retailer offer ingest) calls `clear_cache()`,
   which now also bumps a cache generation embedded in every cache
   key, so an in-flight computation cannot repopulate caches with
   pre-import rows. **Stale risk**: a write bypassing the app
   (direct SQL against Neon, another process) is visible only after
   the TTL or a restart — restart or lower TTLs after such a write.
2. **Derived-pool LRU**: brand/brands/exclude_brands/budget/
   product_type scopes derived from a cached base pool are cached
   in a separate bounded LRU (default ≤6 entries / ≤30k rows,
   `SHOPSMART_DERIVED_POOL_MAX_ENTRIES`/`_MAX_ROWS`, 0 disables;
   full-size copies of the base pool are not cached). Exact filter
   semantics incl. NULL-brand rows dropped by brand IN/NOT IN and
   inclusive budget bounds; entries expire no later than their base
   pool; callers get row copies. `/health` `cache` now also reports
   `derived_pool_entries`, `derived_pool_rows`, `cache_generation`.
3. **Identity flags precomputed once per pool row** (primary
   identity, stored-category quarantine, accessory evidence/kind,
   variant + near-variant key, spec signature, facet attr items),
   reused by facet/count/recommend/refinement/browse/search passes
   instead of re-running classifiers per pass. Accessory sub-type
   is eager for accessory-evidence rows and lazily resolved (exact,
   lru-cached) otherwise. Flags are internal only; displayed rows
   are hydrated full records (asserted no leakage in tests).
4. **Fewer passes**: product-type validation is an existence scan
   over the shared base pool instead of a full facet
   aggregation+count; facet strict counts and q counts use a
   count-only variant dedupe (no variant-option bookkeeping);
   `catalog_categories`/`subcategories`/`ready()` are TTL-cached
   (they were DB round-trips several times per chat turn — a large
   share of the 1.54 s live warm repeat).

Local synthetic (`scripts/perf_profile.py`, 17k laptops / 25,325
rows; before = single run on the pre-pass tree, after = final run;
headline chat scenarios also median-of-5 in a repeated bench):

| Scenario | Before | After |
|---|---|---|
| Cold HP chat | 3,352 ms (seq 3,508) | 3,269 ms (median-of-5 3,359) |
| Dell distinct after HP | 1,041 ms | 887 ms (median-of-5 960) |
| HP warm repeat | 248 ms | 88–91 ms |
| `q=laptop` cold search | 1,590 ms | 2,323 ms (median-of-5 2,166) — identity-flag precompute is paid at pool build; prewarm + 1800 s TTL cover the live path (first search after prewarm 3 ms) |
| First HP chat after prewarm | 1,228 ms | 1,514 ms single run (1,182–1,569 across runs; noise-dominated) |
| Dell distinct after prewarm+HP | 1,053 ms | 761 ms |
| Prewarm | 6,132 ms, pools 2/34,000 rows | 6,669 ms, pools 2/34,000 rows, derived 0/0 |
| Cache after HP+Dell chats | pool 1/17,000 rows | pool 1/17,000 + derived 4 entries/24,847 rows (~12 MB of row-dict copies; values shared) |
| 5 concurrent `q=laptop` cold/warm | 1,558 / 12 ms wall | 2,203 / 12 ms wall |

Counts/tops unchanged in every profile line (HP count 5,677, Dell
3,245, `q=laptop` total 17,000). Tests: backend **302 passed / 1
failed** (baseline 292/1; the failure is the pre-existing
`test_v32` semantic-index test needing optional numpy), frontend
**18/18**. New coverage:
`tests/test_cold_chat_ttl_cache_2026_12_30.py` (TTL defaults/env,
derived exactness incl. NULL brand, LRU bounds/expiry, flag
equivalence, dedupe-count equivalence, import invalidation +
generation bump, category-cache copies, chat correctness/no
leakage).

**Not yet verified live.** After the next staging deploy, re-probe:
`/health` cache stats after prewarm and again >3 min later (pool
must still be warm at, say, +10 min), cold distinct HP chat, Dell
distinct chat, warm repeats, `q=laptop`, and Render memory (derived
LRU adds ≤30k row copies on top of ≤60k base-pool rows). Cold
distinct chat on the free instance will still be seconds-scale when
caches are genuinely cold (first deploy / >30 min idle / eviction);
this pass removes the 3-minute prewarm expiry and the repeated
per-pass work, it does not make a cold single worker fast.

---

## PR #12 live verification — cold-chat TTL cache (2026-12-30, ~22:59–23:10 IST)

Verdict: **FAIL — NOT PROMOTION-READY. PR #12 (`a0bae3e`) deployed live
but the staging instance entered a restart/crash loop within ~1 minute
and never stabilised during this pass.** This is a regression vs PR #11
(HP cold 8.88 s / warm 1.54 s, Dell distinct 6.19 s, audit 60/60
complete): no laptop chat succeeded, the audit could not complete, and
the >4-minute cache-TTL proof failed because caches kept resetting to
zero / health returned 502. Read-only probes only: ~74 staging GETs
(incl. health polls + 39 audit GETs), 8 guest chat POSTs, 3 CORS
preflights (OPTIONS), plus Render API deploy polling. No
push/deploy/DB write by this verification; production untouched.

### Deploy timeline (Render API, `render.py deploys`)

| Time (IST) | Observation |
|---|---|
| 22:59:03 | Merge commit `a0bae3e` ("Merge PR #12: cold chat TTL cache (staging)") created |
| 22:59:05 | Deploy `dep-dcqjuoek1f9s7391gokg` created, trigger `new_commit` (auto-deploy), `build_in_progress` → `update_in_progress` |
| 22:59:48 | Deploy `finishedAt`; status **`live`** (previous PR #11 `0d4d5d3` deactivated) |
| 23:00:11 | First `GET /health` 200 in 1.86 s: `status ok`, Neon PostgreSQL, `catalog_count 45650`, `assistant_version 0.7.6`, groq/auth configured, web_search not configured, `v3_schema_ready`/`master_catalog_ready` true. New cache fields present incl. `derived_pool_entries 0, derived_pool_rows 0, cache_generation 0`; `pool_entries 1, pool_rows 17031, browse_entries 0, facet_entries 2, sorted_entries 0, rank_entries 0` (prewarm partial) |
| ~23:00:26–23:00:42 | `q=laptop` 200 in **14.51 s**, then HP chat 502 and every following probe 502; health 502 at 23:00:42 |
| 23:00:59 | Health 200 again with **all cache counts 0** — instance had restarted |
| 23:01:08–23:01:40 | Prewarm repopulates: pool 1/17,031 → pool 2/32,744, browse 1, facet 2, sorted 1, rank 1 |
| 23:01:56–23:02:12 | Health 502 again (no user load beyond health polls) |
| 23:02:28 | Health 200, cache all 0 (second restart); repopulates to pool 2/32,744 by 23:03:01 (health itself 4.11 s) |
| 23:03:20–23:04:07 | Health 502 (third crash) |
| 23:04:29 | Health 200, pool 1/17,031, facet 2, derived 0/0; light probes run (below), Samsung chat 502 after 8.46 s, then all 502 |
| 23:05:04–23:05:47 | Health 502; 23:06:07 health 200 cache all 0 (another restart) |
| 23:06:12–23:07:21 | Audit attempt (below) — instance crashed mid-run, global probes all 502 |
| 23:07:28, 23:08:24 | Health 502; 23:09:20 health 200 pool_entries 2; ~23:10 health 502 again |

Render deploy status remained `live` for `a0bae3e` throughout — the
deploy succeeded; the running instance is crash-looping (cause not
visible from outside: check Render logs/metrics for OOM-kill vs worker
timeout vs exception, ~23:00–23:10 IST; prewarm + identity-flag /
derived-pool memory on the free instance is the prime suspect, as
crashes also occurred with only health polls while prewarm ran).

### Probe results (before = PR #11 live; after = PR #12 live)

| Check | Before (PR #11) | After (PR #12) | Pass? |
|---|---|---|---|
| Health + cache fields | 200, pool 2/32,744 warm | 200 intermittently; new fields `derived_pool_entries/rows`, `cache_generation` present, but `derived_pool_rows` **0 in every observation** (no chat ever succeeded to populate it) and counts repeatedly reset to 0 on restarts | ❌ |
| Search `q=laptop&limit=5` | 0.29 s first / 0.12 s warm, total 14,801 | **14.51 s**, total 14,801, same real-laptop top-5 (Yoga Slim 7 ₹109,990, Primebook 2 Neo ₹14,990, Vivobook 14 ₹47,990, Acer Nitro V 15 ₹68,990, Vivobook 15 ₹33,990) — then instance crashed | ❌ |
| Chat HP-exclusion cold distinct | **8.88 s** correct | **502** after 6.06 s (first attempt); 502 again 0.38 s in second window | ❌ |
| Chat HP warm repeat | **1.54 s** | **502** 0.60 s (instance already down) | ❌ |
| Chat Dell distinct | **6.19 s** correct | **502** 0.47 s | ❌ |
| Chat Samsung camera ≤₹20k | 3.09 s correct | **502** 0.73 s (down), and **502 after 8.46 s** in second window (crash during request) | ❌ |
| Search `q=iPhone 15 case&limit=10` | 0.24 s, total 42 pure cases | 502 first window; second window **200 in 5.60 s, total 42**, top-5 all real back-cover cases (TheGiftKart/EGOTUDE/Spigen ₹269–₹989), no protector/phone | ⚠️ correct, slow |
| Chat "iPhone 15 case" | 1.31 s, cases top-5 | **502** both windows (0.69 s / 0.37 s) | ❌ |
| Browse Smartphones (Lava) | 0.20 s, total 1,281, Lava A2 one slot | 502 first window; second window **200 in 4.31 s, total 1,281**: Lava A3 ₹1,099, **Lava A2 ₹1,132 one slot, `variant_colours [Dark Blue, Blue]`, `variant_count 2`**, Lava A3 Torch ₹1,209, Nokia 105 Plus ₹1,299 | ⚠️ correct, slow |
| CORS | Prod+preview 200 exact ACAO, evil 400 | Identical at 23:04:36: preflight **200 + exact `Access-Control-Allow-Origin`** for `https://shopsmartai-app.vercel.app` and preview origin (allow-headers incl. `X-ShopSmart-Guest`), evil origin **400** no ACAO; full security header set present | ✅ |

### Cache TTL proof (>4 min post-live, beyond old 180 s pool TTL)

**Failed.** Live at 22:59:48 IST; from 23:03:48 (>4 min post-live)
onward health was 502 or showed freshly-reset/repopulating caches
(23:04:29 pool 1, 23:06:07 all zero, 23:09:20 pool 2, ~23:10 502).
No cache population survived a 4-minute window, so the 1800 s TTL
cannot be confirmed live — the instance does not stay up long enough.
`derived_pool_rows` was never observed above 0.

### Full 27-category audit (`scripts/audit_27_categories.py`, cap 60)

Attempted 23:06:12 IST against a just-restarted instance: **39/60
calls used, run invalidated by the crash loop**. Categories call OK
(27 live, `Gaming` missing / `Other` extra as before); first 6
category searches succeeded with unchanged verdicts (Appliances P2,
Automotive P2, Baby Care P2, Beauty & Personal Care P3, Books &
Stationery P2, Cameras P2), the remaining 21 categories and all 6
price-filter checks were UNTESTED (502), and all 5 global probes
(`q=laptop`, `q=iPhone 13`, Smartphones ≤₹10k, both invalid-input
checks) returned **502**. No category verdict can be updated from
this run; re-run after stability is restored.

### Remaining blockers

1. **P1 crash loop (new, PR #12 regression)** — staging restarts
   every ~1–2 minutes from ~23:00 IST, including under health polls
   alone while startup prewarm runs; laptop search 14.51 s, all
   laptop/phone chats 502. Check Render logs/metrics (OOM vs timeout
   vs exception) immediately; consider rollback to PR #11 `0d4d5d3`
   or a hotfix reducing prewarm scope / identity-flag and
   derived-pool memory on the free instance. No rollback/deploy was
   performed by this verification.
2. **TTL/derived-pool benefit unverified live** — derived pool never
   populated, TTL proof impossible until the instance stays up
   >4 min; then re-probe HP cold/warm, Dell distinct, `q=laptop`,
   Samsung, case chat, and health cache at +4–10 min.
3. **Audit incomplete** — re-run full 60-call audit after the fix.
4. Pre-existing, unchanged: frontend preview browser E2E, catalog
   repair/re-migration (`Other` 1,128, `Gaming` absent, empty-spec/
   stub categories), retailer authorization, signed-in E2E /
   real-device / Lighthouse / promptfoo eval.

---

## P1 hotfix — env mitigation verified live + memory-bound code defaults (2026-12-30, ~23:11–23:19 IST)

**Env mitigation (main agent, before this pass):** Render env set via API
`SHOPSMART_WARM_CACHE=0` + `SHOPSMART_DERIVED_POOL_MAX_ROWS=0`, deploy
`dep-dcqk496c6qcc73aiek4g` triggered; health 200 with cache empty after.
This pass only probed staging read-only (health/search GETs + 4 guest
chat POSTs) and edited the local worktree — **no push/deploy/DB/env
change**; hotfix edits are left for the main PR.

### Stability now (warm off + derived off)

No 502s and no restart in the window; cache counts were identical at
23:13 and 23:19 IST (`cache_generation 0` throughout, derived 0/0 —
consistent with the env mitigation), i.e. the crash loop is stopped
while prewarm/derived stay off. Correctness is intact; cold latency
is the price (first request pays pool build + identity flags):

| Probe (IST) | Result |
|---|---|
| Health ×3, 23:12 | 200, 0.45–0.70 s, `catalog_count 45650`, cache all 0 (no prewarm) |
| Search `q=laptop&limit=5` cold | 200, **15.81 s**, total 14,801, same real-laptop top-5 as PR #12 probe |
| Chat HP-exclusion ≤₹60k | 200, **21.71 s**, 5 Asus/Acer laptops ≤₹59,990, no HP |
| Chat Dell-exclusion ≤₹45k | 200, 6.42 s, 5 laptops ≤₹42,990, no Dell |
| Chat Samsung camera ≤₹20k | 200, 4.79 s, 5 Samsung phones ≤₹19,999 (F41 first) |
| Chat "iPhone 15 case" | 200, 14.03 s, 5 real back-cover cases ₹119–₹149, no protector/phone |
| Health after each + tail polls to 23:19 | 200 every time (0.43–0.85 s); pool peaked 2 entries/32,744 rows after HP chat, later evicted to 3/150 by smaller scopes; derived stayed 0/0 |
| Search `q=laptop` repeat 23:19 | 200, 0.57 s (sorted cache), total 14,801 |

### Root cause (memory, synthetic profile)

One annotated 17,031-row with-attrs pool, measured locally
(RSS + tracemalloc, realistic ~140-char titles, 8 attributes/row):
row data ≈2.9 KB/row (+48.9 MB) and annotation retained ≈5.1 KB/row
(+87.8 MB RSS / 86.2 MB traced). Annotation breakdown: title-keyed
classifier lru caches dominate — `_token_set` frozensets 21.1 MB +
retained token strings 16.3 MB (two token sets per row),
`_primary_identity_cached` tuples ~7.2 MB + lru key tuples, variant
and near-variant strings 3.6 MB each (equal-but-distinct objects),
flags tuples 3.7 MB — plus `_attr_items` 10.5 MB and `_spec_sig`
~3.4 MB. All identity/search lru caches were `maxsize=65536`, so pool
building retained classifier state for essentially every title.
Prewarm then retained **two** such pools (Laptops 17,031 + q=laptop
15,713 fresh objects; synthetic RSS 186 MB → 314 MB) plus a sorted
entry (~+19 MB), browse entries (~+4 MB each, cap was 24), recommend
transients, and — once chats ran — a derived LRU up to 6 entries/30k
row-dict copies (~+14 MB; copies are cheap, they pin nested
attributes/flags) and per-request 17k-row copy-outs, with heavy-work
concurrency 2 letting prewarm and a user request peak together.
Base-pool bound was ≤3 entries/≤60k rows, so nothing stopped this
short of the 512 MB ceiling; the 1800 s TTL kept it all resident
(the 180 s TTL had masked it by expiring prewarm). Derived-pool rows
were never observed live, so derived memory is a contributor, not
the trigger; the trigger is prewarm × annotated pools × classifier
caches.

### Hotfix code defaults (local worktree, not deployed)

TTLs unchanged (pool/browse/facet/count 1800 s, rank 900 s). All
bounds env-tunable; the live env mitigation values remain valid.

- **Classifier/search lru caps**: identity caches 65536 → 4096
  (`SHOPSMART_IDENTITY_CACHE_MAXSIZE`), token-set cache → 1024
  (quarter of it, max 4096), product-search title cache 65536 → 4096
  (`SHOPSMART_SEARCH_CACHE_MAXSIZE`), `equivalent` 32768 → 8192.
  Precomputed row flags are what later passes reuse; lru only covers
  duplicate titles/within-row sharing.
- **Compact flags**: near key shares the variant-key string object
  when equal; exclusion reasons interned; empty/shared protector
  frozensets; accessory sub-type already lazy for non-accessory rows
  (kept). Retained `_attr_items` dropped (facet pass builds items
  transiently); light rows no longer duplicate attribute values into
  a `specs` dict (displayed rows are hydrated full records).
- **Pool caps**: base pool ≤2 entries / ≤20,000 rows **total**
  (`SHOPSMART_POOL_MAX_ENTRIES`/`_MAX_ROWS`, was ≤3/≤60k); a single
  scope larger than the row cap is served uncached. Derived LRU
  default ≤2 entries / ≤12,000 rows (was 6/30k; 0 still disables).
  Browse ≤6 entries (was 24), sorted ≤2 (was 3), facet ≤32 (was 64),
  each env-tunable; oversize browse/sorted lists served uncached.
- **Prewarm**: default steps reduced to largest-category facets +
  browse (one pool), sequential, budget 90 s → 45 s
  (`SHOPSMART_WARM_BUDGET_S`), RSS guard before each step
  (`SHOPSMART_WARM_MAX_RSS_MB`, default 340, 0 disables).
  `SHOPSMART_WARM_FULL=1` restores facets-type/q=laptop pool+search/
  recommend/next-two-browses for a larger instance.
- **Heavy-work concurrency** default 2 → 1
  (`SHOPSMART_HEAVY_CONCURRENCY`): queue instead of doubling the
  transient 17k-row footprint on the free instance.

Synthetic re-profile with the hotfix: annotation retained
86.2 MB → 17.7 MB per 17k pool (~1.0 KB/row); the full
two-pools + 30k derived copies + browse + sorted + copy-out sequence
peaks at RSS 212 MB (was 359 MB) even before the pool caps, which
additionally prevent two large pools coexisting by default.
`scripts/perf_profile.py` counts unchanged (HP 5,677, Dell 3,245,
`q=laptop` 17,000; prewarm steps `facets:Laptops, browse:Laptops`,
pool 1/17,000); trade-off: first `q=laptop` search after prewarm is
cold again locally (~2.3 s synthetic) since its pool is no longer
prewarmed by default.

Tests: backend **311 passed / 1 failed** (baseline 302/1; +9 new in
`tests/test_memory_bounds_p1_2026_12_30.py` — defaults/env, cache
caps, compact flags, oversize-pool-uncached, entry caps, warm-off +
derived-off chat/search correctness, prewarm one-pool + RSS guard;
the failure is the pre-existing `test_v32` semantic-index test
needing optional numpy), frontend **18/18**.

**Not yet verified live.** After the hotfix PR deploys to staging,
re-probe with the env mitigation still on first (health, `q=laptop`,
HP/Dell/Samsung/case chats), then — only with approval — remove
`SHOPSMART_WARM_CACHE=0` / `SHOPSMART_DERIVED_POOL_MAX_ROWS=0` and
watch health cache + Render memory through prewarm and >10 min
(pool must stay ≤20k rows, derived ≤12k, no restarts), then re-run
the 27-category audit. Until then staging stays stable-but-cold
under the env mitigation, and promotion remains blocked.
