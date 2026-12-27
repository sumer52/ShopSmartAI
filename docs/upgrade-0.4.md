# ShopSmart AI 0.4 — implementation and reference matrix

## Architecture

The existing FastAPI, SQLite/Neon PostgreSQL, Groq, Tavily, Neon Auth and Vite application is preserved. The frontend remains native JavaScript, not React. The assistant retrieves catalog IDs and displays the corresponding database facts; the optional web research endpoint remains distinct. There is no live-price claim or simulated stock.

### Design direction
A shopping decision workspace, not a storefront or generic marketing page. Deep petrol (#142329), ink (#101d22), slate teal surface (#1b3036), warm amber (#e8b676), off-white (#f2f2e9) and muted sage (#b6c6c4). The original check-in-shopping-bag mark is an optimized SVG with generated browser and touch icons. Self-hosted Nunito Sans Variable, matching line icons, desktop brief panel, mobile drawers, visible focus and reduced-motion support. A single short Motion entrance complements the branded opening. Historical prices and source links stay with results.

## All 26 requested references

| Repository | Application | Status |
|---|---|---|
| [anthropics/skills](https://github.com/anthropics/skills) | Distinctive visual brief, hierarchy and careful content | Installed design guidance applied |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Local design-system search, retail typography and interaction guidance | Applied |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | Removed generic visuals and unnecessary interface copy | Applied |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Manual craft, responsive and interaction review | Applied |
| [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) | Web interface guideline review | Applied |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | Reusable component structure, accessible dialog and input patterns | Reference; vanilla HTML/CSS implementation |
| [DavidHDev/react-bits](https://github.com/DavidHDev/react-bits) | Subtle animated visual emphasis | Reference; native implementation |
| [magicuidesign/magicui](https://github.com/magicuidesign/magicui) | Restrained interactive animation patterns | Reference; native implementation |
| [motiondivision/motion](https://github.com/motiondivision/motion) | One short brand entrance with reduced-motion handling | Installed and running |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) | Consistent real SVG icon package | Installed and running |
| [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | Vite plugin and utility layer while preserving semantic CSS | Installed and built |
| [fontsource/fontsource](https://github.com/fontsource/fontsource) | Self-hosted Nunito Sans Variable | Installed and built |
| [svg/svgo](https://github.com/svg/svgo) | Brand SVG optimization | Installed and executed |
| [itgalaxy/favicons](https://github.com/itgalaxy/favicons) | Browser and touch icon generation | Installed and executed |
| [langchain-ai/langchain](https://github.com/langchain-ai/langchain) | Explicit candidate/evidence workflow; optional Document-based semantic lab | Lab only; existing Groq client retained |
| [huggingface/sentence-transformers](https://github.com/huggingface/sentence-transformers) | Offline semantic retrieval experiment | Lab only, requires local model |
| [rapidfuzz/RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) | Typo-tolerant matching with exact model-number guard | Installed and tested |
| [meilisearch/meilisearch](https://github.com/meilisearch/meilisearch) | Local search-index experiment | Lab only; no service provisioned |
| [recommenders-team/recommenders](https://github.com/recommenders-team/recommenders) | Relevant-at-k and evidence-grounded ranking evaluation | Approach applied; full framework not installed |
| [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | Catalog integrity audit | Executed against 45,650 records |
| [facebookresearch/faiss](https://github.com/facebookresearch/faiss) | Local semantic vector-index experiment | Lab only, requires local model |
| [pydantic/pydantic](https://github.com/pydantic/pydantic) | Request validation and limits | Existing runtime retained |
| [assistant-ui/assistant-ui](https://github.com/assistant-ui/assistant-ui) | Accessible chat composition, result and suggestion patterns | Reference; no React rewrite |
| [vercel/ai](https://github.com/vercel/ai) | Typed structured messages and pending/error UI pattern | Reference; existing quota-protected HTTP transport retained |
| [microsoft/playwright](https://github.com/microsoft/playwright) | Browser functional regression | Executed locally; CI supplied |
| [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | Chatbot evaluation configuration | Executed: 4/4 checks passed |

The optional search lab is intentionally outside the production dependency set. It is a way to measure the value of embeddings or an external index before adding infrastructure. It has not been run with real embeddings or Meilisearch in this environment, and no new service, model download or external data transfer is enabled by default.

## Local verification

The archived MVP catalog contains 45,650 records from the six declared Kaggle sources, 45,650 distinct IDs, 0 invalid records under the audit schema, 0 duplicate IDs, 51 category labels and INR prices. The earlier README claims 63 reconciled categories; the local archive is not a current production database export and does not verify that number. No production catalog was modified or accessed.

- `python -m unittest discover -s tests -v`: existing 28 cases plus 8 search regression cases.
- `python scripts/audit_catalog.py catalog/products.jsonl`: read-only catalog integrity report.
- Set `SQLITE_FILE` to a populated **local** staging SQLite database and run `python -m scripts.evaluate_catalog`: five actual-catalog grounding and relevance checks.
- `cd frontend && npm ci && npm run build`: production frontend build.
- From project root, `pip install -r requirements-dev.txt`, `python -m playwright install chromium`, `python -m scripts.browser_smoke`: isolated fixture-based browser regression including save/compare, catalog search and mobile drawers.
- With a local **real catalog** API running at port 8000, run `npx promptfoo eval -c promptfooconfig.yaml --no-cache` with provider secrets disabled. Do not evaluate against the production quota-limited service.

The optional lab accepts only explicit local embedding model directories and a loopback Meilisearch service. Install `requirements-search-lab.txt` only in a separate experiment environment. Example: `python -m scripts.search_lab semantic --model /path/to/local/model --catalog catalog/products.jsonl --category Laptops --query "portable computer for programming"`.

## Database and deployment

The importer now validates archives, rejects empty imports and preserves the existing JSONL if a source download or normalization fails. Production PostgreSQL ingestion requires explicit `--allow-postgres` and a migration-authorized connection. Keep private keys out of commits. Existing data and live services are unchanged by this review branch. Live Groq, Tavily, Neon Auth and production PostgreSQL need post-deploy verification with authorized credentials.
