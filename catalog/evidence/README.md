# Authentic staged evidence (2026-12-28)
The 21 JPEG files are sanitized, resized copies recovered from the existing Neon staging branch. All have CC BY 4.0 source attribution and original source URL, matching existing product IDs. Source: Amazon Berkeley Objects — https://registry.opendata.aws/amazon-berkeley-objects/ ; license: https://creativecommons.org/licenses/by/4.0/ . Amazon.com photographs, dataset creation credit Matthieu Guillaumin, Thomas Dideriksen, Kenan Deng, Himanshu Arora, Jasmine Collins and Jitendra Malik. Staged metadata retains original source hashes. Previous inspection reviewed seven exact-ASIN cross-market identities; packaging can differ. This is NOT a claim of Indian-market photos or current availability. Images were resized, transformed to JPEG and stripped of metadata. Reimported copies will have different byte hashes from the original source; provenance report preserves the staged originals' SHA-256 and source IDs.
Three adult footwear catalog products are linked to factual published reference measurement points from the official adidas UK footwear guide, not SKU-specific guaranteed fit or stock. Size guide scope is brand_guidance.
Use only a local copy of the normalized archived database:
```
SQLITE_FILE=/path/to/copy.sqlite python -m scripts.migrate_v3
SQLITE_FILE=/path/to/copy.sqlite python -m scripts.import_evidence catalog/evidence/staging-manifest.json --confirm-source-rights
SQLITE_FILE=/path/to/copy.sqlite python -m scripts.verify_v31_media
```
Do not import on an existing staging DB that already has original photo bytes, because sanitized-copy hashes differ. No restricted review text or identities included. See test results.
