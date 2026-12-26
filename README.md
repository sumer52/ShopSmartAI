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
