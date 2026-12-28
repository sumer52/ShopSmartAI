# Dataset audit
45,650 retained INR historical records, 1,472 recorded brand labels, 24 categories, 123 subcategories and 250,623 attribute values; 5,425 classification-review records. Original raw archive source files not independently available; no current price/stock/discount claims.
| Kaggle slug | Retained records | Reported license |
|---|---:|---|
| promptcloud/flipkart-products-dataset | 6697 | CC0 |
| prothomeshmistry/amazon-electronics-and-accessories-2025 | 9153 | MIT |
| sanskar21072005/amazon-best-sellers-2025 | 99 | CC0 |
| shivamb/fashion-clothing-products-catalog | 11778 | CC0 |
| shrutiambekar/smartphone-specifications-and-prices-in-india | 1020 | CC0 |
| vibishjoe/2026-laptop-prices-and-specifications-in16k-items | 16903 | MIT |
See catalog-audit.json for exact source URLs, attributed authors, licenses, historical import/missingness, brand/attribute distribution. 43,685 title/currency identities, not necessarily duplicate variants. 9,218 ratings; no original review counts; 26,056 recorded, unverified purchase URLs. Six obvious accessory/non-product misclassifications guarded against in category search; broader queue still needs review.
- Amazon Berkeley Objects: 21 genuine sanitized source photos, seven manually reviewed cross-market exact-ASIN product matches; CC BY 4.0, see catalog/evidence/staging-manifest.json and staging-image-provenance.json. Original source asset attribution retained; images not live offers.
- adidas official UK footwear guide: 15 published reference points linked to three historical catalog products, no guarantee of fit or variants.
- Flipkart Products mirror: previous local stage 19,920 records from 20,000 rows (78 invalid-price, 2 duplicate PIDs skipped); reported CC BY-SA 4.0, source URL/image checks and rights pending. Amazon Sales Dataset: 311 exact-ASIN bundles across actual records, reported CC BY-NC-SA; noncommercial local only. See flipkart-source-audit.json, amazon-source-audit.json and staged-source-statistics.json. 65,570 prior staged products not all deployed. 20 bundle checks in former workspace passed but earlier output file was lost on restart; must reproduce with authorized original restricted archive. No review text in the repository or Neon staging.

## V3.2 recovered archive audit (2026-12-28)
Private noncommercial local archive contains 65,570 product records (45,650 retained core + 19,920 restricted mirror), 311 aggregate review bundles, 350 image URL records across 311 products, and no individual review texts or image bytes in this archive. Public-default evidence returns zero of those restricted items; explicitly opted-in local review analysis finds 311/311 bundles. Source licensing and URL liveness are not verified by this test. No restricted text, links or product rows from the restricted mirror were added to the public repository. On an isolated copy the repair script suppressed 3 ambiguous normalized RAM values while all 65,570 payload hashes and the entire queue hash matched the original; 6,121 review-queue entries remain. No production DB mutation occurred. See artifacts/test-results/v32-actual-audit.json and v32-quality-*.json.
