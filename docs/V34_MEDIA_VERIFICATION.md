# V3.4 media and accessibility checkpoint — 2026-12-28
Scope: five requested features. Changes on the existing PR branch, not main or any production URL.

## Catalog media
- Official Amazon Berkeley Objects: https://registry.opendata.aws/amazon-berkeley-objects/ (CC BY 4.0; 2023 licence update), original docs https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/README.md.
- All 16 listing shards scanned (147,702 listings); 9,153 distinct recorded Amazon India ASINs examined; 10 exact ASIN joins, source title/variant checked (including MX Spanish pack and JP dimension title). Same ASIN is historical listing evidence, not verification of current packaging or variant. 56 distinct downloaded JPEGs, 70 product-photo associations (14 cross-listing associations); no unavailable links filled artificially.
- Staging PostgreSQL: 45,650 products unchanged; 21 → 70 image associations, 7 → 10 products, 3 → 10 guide-linked products, 0 permitted reviews. See v34-staging-counts.json.
- Isolated actual SQLite integration: 70/70 image serving, decode, product-card attachment, exact-source result in top five and zero-budget exclusion; distinct image held-out relevance: 14/56 top one and 50/56 top five. This is not adequate SKU recognition or proof of catalog-wide support. See v34-real-media-legacy.json.
- Image attribution and variant disclaimer visible in product card; source paths and original SHA256 in v34-source-media.json. Store altered images (resize/metadata stripped), preserve source links and credit. No binaries or dataset archives in Git.
- Optional CLIP ONNX implementation (Xenova/clip-vit-base-patch32, MIT; source https://huggingface.co/Xenova/clip-vit-base-patch32) requires operator-installed model file and an index built with scripts/build_visual_index.py. Initial model loaded and 70 associations indexed. Automatic security review initially blocked inference due to possible runtime telemetry. User subsequently approved the isolated local rerun. Documented telemetry disabled before session creation; Linux seccomp independently blocked socket/connect syscalls and denied the AF_INET probe. Both index creation and actual API verification completed in the isolated process. 70/70 exact-source and budget checks, 17/56 held-out top one, 53/56 held-out top five at threshold 0.60; p50 104.70ms, p95 180.73ms, p99 1922.98ms for 70 sequential actual-image API queries (small corpus and one local host). Legacy remains default until the operator installs trusted model/index and verifies deployment.
- CLIP model original downloaded SHA256: 583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299. Index is not checked in. Model and index must be initialized together; stale/mismatched index falls back to legacy. Locally verified on this narrow corpus; production and broad visual relevance unverified.
- Actual photo coverage: 10/45,650 = 0.0219% of catalogue. Need further licensed exact-ID photo inventory, not generated photos.

## Size assistance
10 records, 219 published exact/reference or range midpoint API tests passed. adidas 6 adult shoe records use official adult UK heel-to-toe guide, Nike women's shoes use official US women's foot-length points with inches converted to cm; adidas shorts and Nike regular men's and women's tops use official body measurement ranges. Sources:
- https://www.adidas.co.uk/help/size_charts/men-shoes and https://www.adidas.co.uk/help/size_charts/women-shoes
- https://www.nike.com/gb/size-fit/womens-footwear
- https://www.adidas.co.uk/help/size_charts/men-pants_shorts
- https://www.nike.com/gb/size-fit/mens-tops-alpha
- https://www.nike.com/gb/size-fit/womens-tops-alpha
Use published numeric facts only, not copied site graphics/text; brand guides are not manufacturer-confirmed SKU availability or guaranteed fit. Chart source and sizing system shown; no inferred size. Child and unsupported products remain unknown.

## Reviews
No legally deployable genuine review text verified. McAuley 2023 dataset publisher explicitly states that it cannot grant a license and makes the data available primarily for research: https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/1. Do not assume a Kaggle/GitHub mirror grants downstream rights. Existing review source manifest supports authorized source text; summary distinguishes cue phrases, negated praise, review counts, aggregate bundles and limited evidence. UI displays historical rating/count separately from review text. No external review records imported; requires rights-cleared data matched by exact SKU or genuine opt-in first-party data.

## Voice
Browser SpeechRecognition and MediaRecorder retain recognized transcript confirmation. Existing Groq provider stays opt-in; optional local faster-whisper (MIT; no key) uses operator-supplied local model, CPU, bounded concurrency; all audio validated, compressed media decoded with FFmpeg capped at 30 seconds, no runtime download. No silent remote provider fallback. The local provider default allows English only; Hindi and Telugu must not be enabled before a model passes validation. Browser/Groq languages are unchanged. Tests for invalid compressed headers, 31s recordings and quota gating.
- Public Google FLEURS (CC BY 4.0) English, Hindi and Telugu dev samples, three each: https://huggingface.co/datasets/google/fleurs. Source filenames/reference, transcripts, hashes and timing in test-results. Test samples not real shopper data; audio files excluded from git.
- Base model initially returned 503 due to PyAV metadata keyword compatibility; failed artifact retained. PCM-array inference fix then yielded real transcripts for 9/9, with poor Hindi/Telugu recognition. Small multilingual model: English 3/3 passed (aggregate WER 11.59%), Hindi 0/3 (49.45%), Telugu 0/3 (100% including one inference failure). Actual FastAPI English request 200 with exact sample transcript, 4.343s elapsed on base model. Small model runs up to 54.85s and is not deployment-ready. Accuracy threshold exploratory WER ≤25%; not proof of shopping accuracy. Live mic, hosted Groq and multilingual accuracy remain unverified. Never enable unvalidated model by default.

## Reproduce
With an isolated catalog copy (not production):
```bash
python -m scripts.fetch_abo_v34 /outside/repo/abo --confirm-source-rights
SQLITE_FILE=/outside/repo/core.sqlite python -m scripts.import_verified_media_v34 /outside/repo/abo --confirm-source-rights --report artifacts/test-results/v34-source-media.json
SQLITE_FILE=/outside/repo/core.sqlite python -m scripts.verify_v34_media --legacy --report artifacts/test-results/v34-real-media-legacy.json
python -m unittest discover -s tests -v
```
Optional neural visual model: install requirements-visual.txt in an isolated environment with egress blocked and review telemetry before enabling. Install requirements-voice.txt and FFmpeg for offline voice; configure VOICE_TRANSCRIPTION_ENABLED=true, VOICE_TRANSCRIPTION_PROVIDER=local, VOICE_LOCAL_MODEL_PATH to a trusted local model. No model archive or credential committed. Use scripts/verify_v34_voice.py with local FLEURS test audio and metadata.

## Test checkpoint
113/113 local unit/API tests passed; frontend Vite build succeeded (Rollup third-party comment warning, no build error). Local Playwright attempt could not launch Chromium: system wrapper pointed at missing binary, and Playwright browser download failed; browser verification deferred to GitHub Actions. CI run 52308697228: PostgreSQL integration passed; browser failed waiting for disabled-provider message because FFmpeg was missing. Fix: availability gate before compressed decoding, explicit FFmpeg installation in CI, new regression tests. Rerun pending. No production verification. Retain failed voice run and holdout deficiencies. 4/40 strict verified rows remain; NO-GO for production.

Approved isolated CLIP rerun: scripts/offline_visual_verification.py enforces Linux seccomp network guard (hard-fails when unavailable); artifacts/test-results/v34-clip-offline-index.log, v34-clip-offline-test.log, v34-real-media-clip.json. Retained initial unthresholded holdout separately. No customer inputs used.
