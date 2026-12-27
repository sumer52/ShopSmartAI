# ShopSmart AI

Preference-led product discovery and comparison. FastAPI, Neon PostgreSQL, Neon Auth, Groq, Vite. This is a catalog-based shopping assistant, not a live price aggregator.

## Features
- 45,650 licensed historical Kaggle catalog records; 63 reconciled categories. See catalog/sources.json and LICENSES.md.
- Guided preference discovery, saved products, product comparison and evidence-based ranking.
- English, Hindi and Telugu chatbot responses; rule-based guest mode and signed-in Groq preference extraction.
- Neon managed email/password + email OTP verification. FastAPI validates signed JWTs; cloud workspaces keyed by verified subject. Guest history stays on the device.
- Free-tier AI limits: 40 requests/account/day and 400 total/day. Catalog fallback on Groq errors/limits. Do not put provider or database keys in frontend code.

## Development
```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m backend.import_kaggle --import-db # downloads source datasets; do not run against production by default
uvicorn backend.main:app --port 8000
cd frontend && npm ci && npm run dev
```
Frontend dev server proxies to local backend. For cloud build set VITE_API_BASE to HTTPS Render service URL. Backend uses DATABASE_URL from Neon, NEON_AUTH_BASE_URL and NEON_AUTH_JWKS_URL, GROQ_API_KEY, FRONTEND_ORIGINS. Build frontend with npm ci && npm run build. Add verified production frontend domain to Neon Auth trusted domains.
```sh
python -m unittest discover -s tests -v
```
Prices, ratings, brands and specifications are historical snapshots and may be incomplete. Category-specific thresholds are heuristics, not benchmarks. Email provider's shared SMTP is for development; configure custom SMTP before broad production launch. Do not publish a Groq API key or rely on free tier for a commercial SLA. Production uses a dedicated least-privilege database role: read-only catalog and read/write workspace and quota tables. Configure backups, monitoring, privacy policy and account lifecycle controls before a broad launch.

## Assistant v0.3 — conversational RAG
- Conversational intent routing for greetings, general questions, category browsing, requirements, exact model queries, follow-up comparisons and explicit web research.
- Hybrid retrieval uses a Postgres GIN full-text index over normalized catalog text plus structured budget/specification filters and exact model-name matching. This is retrieval-augmented generation, not vector embeddings. Groq receives only the retrieved candidate facts and selects a verified product ID and existing evidence fields; the server renders actual database names and prices.
- Tavily provides live web research only when explicitly requested. Sources are separately labeled and linked; web findings are not inserted into the catalog. Use a private server-only TAVILY_API_KEY. Configure WEB_DAILY_LIMIT and WEB_MONTHLY_LIMIT for the free plan; per-user and shared guest search limits apply.
- Signed-in users get private cloud memory. Limited guest AI uses a shared daily allowance; no paid services are required.
- To prepare the Postgres search index with a migration/owner role: CREATE INDEX IF NOT EXISTS products_search_fts ON public.products USING gin(to_tsvector('simple', search_text)); do not grant runtime DDL privileges.

## Assistant v0.3.4 — shopping conversation improvements
- Explicit "only [brand]" is a hard catalog filter; "any brand" removes it.
- "Show cheaper alternatives" searches below the cheapest displayed INR product, preserving category, feature minima and brand constraints. A numeric budget change remains authoritative.
- "Compare first and third" compares precisely those displayed products; follow-up detail requests preserve the original reference order.
- "Where can I buy it?" asks which model if several were shown, then routes to separate Tavily research. It never fabricates a purchase link. Seller pages must still be checked for price and availability.
- The runtime router prompt now explicitly defines these behaviors and guards factual claims. Historical data remains separate from current search results.
- Offline regression tests use isolated SQLite fixtures and mocked external providers; live Groq/Tavily and production PostgreSQL still require deployment configuration and smoke testing.

## Assistant v0.3.5 — catalog-first product questions
- Product availability questions check the imported Kaggle database before asking for preferences. Named models and product types work without Groq; exact numbered model identifiers are never replaced by similar models.
- Catalog listings display counts and categories from the loaded database. Every catalog answer explicitly attributes its evidence to imported historical Kaggle datasets; product cards retain their original source links.
- Product-specific budget refinements preserve the requested item rather than substituting an unrelated category product. A product that exists but fails the stated constraints is distinguished from an absent record.
- Broad branded category requests use a deterministic brand filter; grocery and common-item recommendations do not require an unnecessary intended-use question.
- Device search rejects common tablet, smartwatch and television accessories; explicitly requested accessories are only returned when their full title phrase matches.
- Catalog data is not current stock, and record counts are raw dataset records, not unique in-stock products. No live retailer claim is made unless separately researched.
- Verified 45,650 stored records across 63 category labels and six sources in the existing database (2026-12-27, read-only). The tests use isolated SQLite fixtures and sample records, not production writes.
