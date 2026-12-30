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
