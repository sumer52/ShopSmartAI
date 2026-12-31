# ShopSmart performance fix — 2026-12-31

Scope: staging only (`shopsmartai-v4-staging.onrender.com`, free Render
Oregon + Neon `aws-us-west-2`). Read-only live probes; code fixes are
local in this worktree. **No push, deploy, env change, DB write,
production change, or paid upgrade was made.** Live numbers below are
the *before* state (deployed build); local numbers are before/after on
the synthetic profile. Nothing here claims the fixes are live.

## Verdict in one paragraph

The database is not slow and the region pairing is not the problem:
Render Oregon and Neon `aws-us-west-2` are the same metro, branches
are all `ready`, catalog is 45,650 rows / 27 categories, and warm
small requests answer in 0.37–1.0s including TLS from the probe VM.
Staging feels slow because (1) the free Render instance is **0.1 CPU /
512MB, single worker**, so every Python pass over a 17k-row category
pool costs 3–10× local time; (2) **pool thrash**: the candidate-pool
cache was capped at 2 entries, so small searches evicted the
17,031-row prewarmed Laptops pool and the next laptop chat paid a
full reload (26.8s live); (3) alternating *large* scopes
(`q=laptop` 15,713 rows vs Laptops category 17,031) cannot coexist
under the 20k-row memory cap, so each switch is cold by design;
(4) per-request waste: uncached `GROUP BY` in `/health`, COMMIT
round-trips on read transactions, a 10-query guardrail N+1 per chat,
no gzip, and 84–116KB chat payloads. Items in (2) and (4) are fixed
in code below; (1) and (3) are the free-tier ceiling.

## Live timing matrix (before, 2026-12-31 05:59–06:00 IST)

Sequential `curl`, new connection each (TLS ~0.10–0.17s included),
5 guest chats. Instance was already warm at first hit (health 0.51s,
pool 1/17,031 prewarmed) despite ~57 min since the previous probe —
no spin-down cold start observed this pass. TTFB ≈ total everywhere:
server compute, not download, is the cost.

| Probe | Total | Size / note |
|---|---:|---|
| `GET /health` ×3 | 0.51 / 0.45 / 0.50s | 575 B, catalog 45,650 |
| `GET /api/categories` ×2 | 0.39 / 0.37s | 2,214 B, 27 categories |
| `GET /api/config` | 0.62s | 467 B |
| `GET /api/products?q=laptop&limit=5` #1 | **16.77s** | distinct scope vs prewarm |
| same #2 (warm) | 0.74s | ~23× faster |
| `q=iPhone 15 case` search | 0.81s | total 42 |
| `q=Samsung phone` search | 0.64s | |
| browse Smartphones ≤₹10,000 | 1.00s | 16,581 B |
| browse Laptops | 0.79s | browse cache masks pool loss |
| chat "Hi" | 0.72s | 0 products |
| chat Samsung ≤₹20,000 camera | 2.64s | **115,780 B**, 82 matches |
| chat "HP nahi chahiye laptop under 60000" | **26.76s** | **83,612 B**, pool had been evicted |
| chat "iPhone 15 case" | **16.62s** | 29,214 B, 42 matches (search: 0.81s) |
| chat Samsung repeat (warm) | 1.82s | identical bytes |
| `GET /health` after chats | 0.34s | pool 2/1,458, derived 1/9,558 |

Cache evolution is the smoking gun: initial pool **1 entry / 17,031
rows** → after search/browse **2 entries / 96 rows** (large pool
evicted by small scopes under the 2-entry cap) → after chats
2/1,458 + derived 1/9,558. Earlier same-day evidence
(`docs/STAGING_VERIFICATION_2026-12-30.md`): first HP chat after
prewarm 10.08–10.57s, warm repeat 1.44s, laptop clarification 22.06s,
`q=laptop` cold 16.87–18.79s / warm 0.59s.

Frontend is not the bottleneck: production HTML+JS+CSS ≈72KB
identity-encoded sequential from the probe VM; browsers get gzip,
parallelism and keepalive. Staging preview is SSO-protected (302,
not bypassed). Local dist: main JS 152KB/50KB gzip, CSS 73KB/16KB
gzip, Neon Auth chunk 160KB/48KB gzip (lazy), motion 14KB/5.5KB
gzip (lazy), Nunito latin+extra ≈43KB actually fetched
(unicode-range subsets, `font-display:swap`).

## DB / host health (read-only)

| Area | Finding |
|---|---|
| Neon | Project `ShopSmartAI`, region `aws-us-west-2`, PostgreSQL 18; 6 branches all `ready` (`main` primary + 5 backup/migration branches) |
| Render | `shopsmartai-v4-staging`, **free plan, Oregon, 1 instance, 1 uvicorn worker**, auto-deploy on commit, latest deploy live 05:56 IST |
| Region pairing | Same metro — DB RTT is intra-region (low single-digit ms expected; not directly measured). "Neon us-west latency" is not the root cause; user→Oregon distance + 0.1 CPU is |
| Indexes (code-defined) | FTS GIN on `to_tsvector('simple',search_text)`, classification `(category_id,product_type_key,brand_id)`, attribute lookups, `(currency,price,id)`, category/price. No `pg_trgm` |
| Connection pool (before) | Hand-rolled, 4 idle max, **no idle eviction/validation** (dead socket after Neon scale-to-zero fails first query), unbounded creation on burst, COMMIT on every read transaction, rollback again on release |

## Root causes, ranked

1. **Free-tier CPU (0.1 CPU) × Python pool passes.** A cold chat is
   ~6 passes over up to 17k rows: identity annotation (1.5s local),
   3 facet aggregations, scoring+sort+dedupe, strict-browse tail,
   plus ~15 DB round-trips. Local cold HP chat 3.56s → live
   10–27s depending on pool state. Heavy-work gate = 1, so prewarm
   or another user queues ahead.
2. **Pool thrash (fixed).** 2-entry cap + FIFO eviction: small
   scopes evicted the large prewarmed pool. Rows bound memory, not
   entries — the cap was stricter than the memory budget required.
3. **Large-scope alternation (ceiling).** `q=laptop` (15,713) and
   Laptops (17,031) and Computer Accessories derived (9,558) cannot
   coexist in 20k rows / 512MB. Each switch reloads + re-annotates.
   They also cannot be derived from each other exactly (FTS scope
   vs stored-category scope differ in membership and ordering).
4. **Per-request waste (fixed).** `/health` GROUP BY + schema probe
   per page load; read transactions committing; guardrail fetching
   each displayed product individually (×2 with comparison);
   `ranking_evidence` join per recommend despite 0 authorized
   reviews; `dataset_statistics` recomputed per call; no gzip;
   refinement facets up to 200 brands + 18×200 values in every chat
   body (live chat payloads 84–116KB).
5. **Frontend waterfall (fixed).** Page load fired config→auth
   chunk (160KB)→session, retailer status, and
   `Promise.all(health, categories)` gating category render on the
   slowest call — all competing on one cold worker.

## Fixes implemented (local, uncommitted worktree)

Backend:

- **Pool thrash**: base pool 2→**6 entries** (row cap unchanged
  20,000), derived 2→**4 entries** (12,000 rows unchanged),
  **smallest-first eviction** so a small scope never evicts the
  large prewarmed pool when dropping another small scope suffices.
- **Prewarm**: adds facets-type for the largest category (exact
  chat scope, derives from resident pool) and facets for the
  largest other category that fits the remaining row budget
  (live: Smartphones 1,408 beside Laptops 17,031 = 18,439 ≤
  20,000). Never prewarms a scope that would evict the first pool.
  RSS/budget guards unchanged.
- **Read-only transactions**: pooled Postgres connections are
  autocommit; `transaction(readonly=True)` (pool fetch, facets,
  categories, hydrate, search, retrieval, session get, stats,
  schema probes) pays no BEGIN/COMMIT/ROLLBACK round-trips. Write
  transactions issue explicit BEGIN/COMMIT — atomicity unchanged.
- **DB pool hygiene**: idle eviction at 240s
  (`SHOPSMART_DB_IDLE_S`, before Neon free scale-to-zero ~5 min),
  `SELECT 1` validation after >60s idle, TCP keepalives,
  prepared statements disabled on Neon `-pooler` endpoints
  (PgBouncer transaction mode), kept on direct endpoints.
- **Caches**: `stats()` TTL cache (`SHOPSMART_STATS_TTL_S`, default
  1800s, cleared by ingest/`clear_cache()`); positive
  `v3.schema_ready()`/`evidence.ready()` cached per DB;
  `ranking_evidence` 900s per-scope cache cleared on review
  ingest/refresh; `dataset_statistics()` TTL cache.
- **Guardrail N+1**: one batched `all_matches` for
  products+comparison ids instead of ~10 `get_product` calls.
- **Payload**: chat refinement caps — brands 200→100 (UI renders
  ≤100), attribute values 200→60, product types →50. Facets API
  itself unchanged.
- **Compression/cache headers**: `GZipMiddleware` (≥1KB, excluding
  `/api/chat/stream` so status-first events are never buffered);
  shared `Cache-Control: public, max-age=60,
  stale-while-revalidate=300` extended to catalog search/browse/
  filters/price-range/brands GETs. Chat/workspace/compare remain
  `no-store`.

Frontend:

- Categories render on arrival; `/health` no longer gates them.
- Auth config + retailer status deferred to idle / after catalog
  meta; Neon Auth chunk loads only for returning signed-in users
  (`ssWasSignedIn` flag) or explicit sign-in click — guests skip
  ~160KB JS download+parse.
- Motion chunk deferred to idle.

Tests: `tests/test_performance_fix_2026_12_31.py` (9 tests: stats
cache/invalidation, readonly no-commit, write commit/rollback, pool
idle eviction/validation, pooler prepared-statement handling,
refinement caps, ranking-evidence cache, small scopes not evicting
large pool, gzip/cache headers). Prewarm/limits assertions updated
in the two 2026-12-30 perf test files.

## Local before/after (`scripts/perf_profile.py`, synthetic 25,325 rows)

Same machine, same fixture; live CPU is a multiple of these.

| Path | Before | After |
|---|---:|---:|
| chat HP-exclusion laptop, cold | 3,560ms | **3,040ms** |
| chat Dell-exclusion distinct, cold | 3,944ms | **382ms** recommend / chat seq 879ms |
| first HP chat after prewarm | 3,843ms | **3,048ms** |
| seq HP cold → Dell distinct → HP warm | 4,385 / 972 / 93ms | **3,093 / 879 / 84ms** |
| search `q=laptop` cold / warm | 2,335 / 3ms | 2,133 / 3ms |
| prewarm (background) | 2,629ms, 1 pool/17,000 | 3,120ms, 2 pools/18,401 (more warmed) |
| peak RSS (profile) | 258MB | 263MB |

The Dell-distinct improvement is the derived-pool entry raise +
caches; HP cold remains dominated by identity annotation + facet
aggregations over 17k rows, which only precompute-at-import or more
CPU removes. Expected live effect (estimate, not measured): health
and page-load tail down (no GROUP BY/commit round-trips), small
searches no longer evicting the laptop pool removes the 26.8s-class
chat after browsing, gzip cuts chat/search transfer ~5×, guest
first load skips the auth chunk. Distinct *large*-scope switches
stay 10–30s on free CPU.

## Index proposals (propose only — no DB write made)

At 45,650 rows seq scans are cheap; dominant costs are returning
17k rows, JSON extraction and Python ranking. Verify with
`EXPLAIN ANALYZE` on a branch before applying any of these as the
owner role:

```sql
-- 1. STRONG: substring LIKE on lower(name) has no index today
--    (accessory kind prefilter, q fallback, legacy search scan).
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX CONCURRENTLY IF NOT EXISTS products_name_trgm
  ON products USING gin (lower(name) gin_trgm_ops);
CREATE INDEX CONCURRENTLY IF NOT EXISTS products_search_text_trgm
  ON products USING gin (search_text gin_trgm_ops);

-- 2. MODERATE: category browse ORDER BY price,id without currency.
CREATE INDEX CONCURRENTLY IF NOT EXISTS products_category_price_id
  ON products (category, price, id) INCLUDE (name, brand, currency);

-- 3. SPECULATIVE: covering classification lookup for pool fetch.
--    Laptops is 37% of the table; planner may seq-scan anyway.
CREATE INDEX CONCURRENTLY IF NOT EXISTS pc_category_cover
  ON product_classifications (category_id, product_id)
  INCLUDE (subcategory_id, product_type_key, brand_id, fingerprint);

-- 4. LOW: session-delete / variant FK paths.
CREATE INDEX CONCURRENTLY IF NOT EXISTS comparison_history_session
  ON comparison_history (session_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS product_variants_product
  ON product_variants (product_id);
```

Also verify live (read-only `EXPLAIN`): the FTS GIN index actually
exists in Neon (it is created in `create_schema`, not verified
present), and whether `DATABASE_URL` uses the pooled endpoint.

## Free-tier ceiling and exact upgrade effect

What code cannot fix on free tier:

- **Spin-down**: free Render sleeps after 15 min idle; wake takes
  ~1 min, then prewarm runs behind the first requests. An external
  keepalive ping would burn the 750 free instance-hours/month and
  fight the platform's intent — not implemented, not recommended.
  The honest in-app mitigation already exists: page load fires
  health+categories immediately (wake starts before the user
  types), status-first chat streaming shows progress, and the
  "Waking up the catalog server…" copy sets expectations.
- **0.1 CPU**: every cold distinct-scope chat/search is seconds of
  Python. Caching makes repeats fast; first-of-scope stays slow.
- **512MB**: 20k-row pool cap ⇒ large scopes evict each other.
- **Neon free scale-to-zero** after 5 min idle: first query pays
  compute resume (few hundred ms) — minor vs the above.

Upgrade options (list prices checked 2026-12-31 via public pricing
summaries; confirm in dashboards before buying):

| Upgrade | Price | Exact effect for ShopSmart |
|---|---|---|
| Render Starter (`0.5c-512mb`) | **$7/mo** | No spin-down (removes ~1 min wake + prewarm race), **0.5 CPU = 5× free** ⇒ cold distinct chat/search roughly ÷5 (26.8s-class → ~5s, 10s first-chat → ~2s, warm chat 1.8s → well under 1s). Same 512MB, so pool cap/thrash unchanged |
| Render Standard (`1c-2g`) | **$25/mo** | 1 CPU (10× free) + **2GB RAM**: raise `SHOPSMART_POOL_MAX_ROWS` to ~34k + `SHOPSMART_WARM_FULL=1` so Laptops + `q=laptop` pools coexist, ending large-scope thrash; cold chat ~1–3s class. This is the tier that fixes *all three* ceilings |
| Neon Launch | usage, $0.106/CU-hour + $0.35/GB-month, no minimum | Can disable scale-to-zero (always-on 0.25 CU ≈ $19/mo if never suspended; far less if it still suspends). Removes few-hundred-ms DB resume only — **not** the bottleneck; buy Render first |

Recommendation: Starter $7/mo is the single highest-value change
(no sleep + 5× CPU). Standard $25/mo only if alternating large
scopes must also be warm. Neon stays free until CU-hours/egress
limits actually bite.

## Remaining structural work (not done, needs decision)

1. **Precompute at import**: identity flags, variant keys, facet
   aggregates as stored columns — eliminates most cold-scope cost
   on any tier. Migration + importer change; biggest code win left.
2. **Slim pool rows** (drop `raw`/`evidence`/`unit` from retained
   attributes, intern repeated strings) then re-test whether two
   large pools fit 512MB before raising the row cap by env.
3. **Top-K recommend** instead of full sort+dedupe for 5 rows
   (needs ordering/count equivalence tests).
4. Lazy-load refinement facets after chat render; bundle-split
   catalog/compare/account UI; reuse httpx clients for Groq/JWKS.
5. Verify FTS index + pooled endpoint on Neon; apply index
   proposals above only after `EXPLAIN ANALYZE` on a branch.

## Verification

- Backend: **355 passed** (346 baseline + 9 new), 1 deselected
  (`test_v32` semantic-index test — optional `numpy` not installed
  in this venv, pre-existing), 1,129 subtests passed.
- Frontend: **113/113 tests passed**, `npm run build` succeeds
  (main 152KB/50KB gzip).
- Perf profile before/after above; RSS within previous bounds.
- Live: read-only probes only (matrix above). Fixes are **not
  deployed** — re-measure the same matrix after the next staging
  deploy, especially: health time, pool state after small searches
  (large pool must survive), HP chat after browsing, chat payload
  bytes with gzip.
