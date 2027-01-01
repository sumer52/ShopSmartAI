# Catalog change manifest — 2026-12-30

Read-only machine validation. **No database was written, no production data was changed, and no reclassification has been applied.** Any migration requires separate explicit owner approval (see gate below).

## Inputs and honest scope

- database /home/hatch/workspace/ShopSmartAI-v4-fix/catalog/local.sqlite is empty (0 bytes); 0 local records
- csv /home/hatch/workspace/user/files/ShopSmartAI_all_27_categories_inventory_20261230.csv is the category-inventory aggregate (45650 staging records across 27 categories); per-record candidates cannot be derived from aggregates
- 218 title-evidence SAMPLE records parsed from /home/hatch/workspace/user/files/ShopSmartAI_all_27_categories_audit_20261230.md (stratified sample, not all records)
- dry-run SQL written to docs/CATALOG_MIGRATION_DRY_RUN_2026-12-30.sql (guarded dry-run; running it changes nothing)
- rollback SQL written to docs/CATALOG_MIGRATION_ROLLBACK_2026-12-30.sql
- Staging catalog total (audit evidence): 45,650 records.
- Records machine-validated in this run: 218.
- **This is not an all-record manifest.** The local catalog is empty and no staging export was available to this run. An all-record manifest requires a read-only staging DB export (owner-approved), then: `python3 scripts/catalog_change_manifest.py --db <export.sqlite> --json-out manifest.json --md-out docs/CATALOG_CHANGE_MANIFEST_2026-12-30.md`. Counts below describe only the records actually validated; they are not extrapolated to 45,650 and not a claim that every product was manually verified.

### Staging inventory (aggregate evidence CSV)

| Category | Staging records |
|---|---:|
| Appliances | 33 |
| Automotive | 1 |
| Baby Care | 2 |
| Beauty & Personal Care | 1,894 |
| Books & Stationery | 509 |
| Cameras | 93 |
| Clothing | 7,158 |
| Computer Accessories | 5,278 |
| Fashion Accessories | 3,283 |
| Footwear | 1,151 |
| Furniture | 6 |
| Groceries | 4,227 |
| Headphones | 732 |
| Home & Kitchen | 592 |
| Laptops | 17,031 |
| Other | 1,128 |
| Other Electronics | 153 |
| Pet Supplies | 30 |
| Services & Plans | 130 |
| Smartphones | 1,408 |
| Smartwatches | 272 |
| Sports & Fitness | 36 |
| Tablets | 58 |
| Televisions | 101 |
| Tools & Hardware | 2 |
| Toys & Games | 33 |
| Watches | 309 |
| **Total** | **45,650** |

## Candidate-change summary (validated records only)

- Total validated: 218
- Candidate reclassifications (high-confidence identity mismatch): 43
- Uncertain -> review queue (excluded from strict recommendations, raw values preserved): 25
- Unchanged and certain: 150
- Price/spec flagged (₹1, implausible floor, rotated/conflicting/impossible spec values quarantined as unknown): 11

## Per-category before/after candidate counts (validated records)

| Category | Before | After candidates |
|---|---:|---:|
| Appliances | 9 | 7 |
| Automotive | 1 | 1 |
| Baby Care | 2 | 3 |
| Beauty & Personal Care | 9 | 9 |
| Books & Stationery | 9 | 6 |
| Cameras | 9 | 9 |
| Clothing | 9 | 9 |
| Computer Accessories | 9 | 18 |
| Fashion Accessories | 9 | 7 |
| Footwear | 9 | 6 |
| Furniture | 6 | 6 |
| Groceries | 9 | 9 |
| Headphones | 9 | 7 |
| Home & Kitchen | 9 | 11 |
| Laptops | 9 | 12 |
| Other | 9 | 3 |
| Other Electronics | 9 | 20 |
| Pet Supplies | 9 | 9 |
| Services & Plans | 9 | 8 |
| Smartphones | 9 | 11 |
| Smartwatches | 9 | 11 |
| Sports & Fitness | 9 | 5 |
| Tablets | 9 | 9 |
| Televisions | 9 | 9 |
| Tools & Hardware | 2 | 3 |
| Toys & Games | 9 | 1 |
| Watches | 9 | 9 |

## Expected staging counts if ONLY these candidates applied

Inventory aggregate +/- validated candidate deltas only. **Not extrapolated**: unvalidated records are assumed unchanged, so this is the exact expected result of a sample-candidates-only migration, not a forecast for an all-record migration. Same-category type changes move no category count. Only categories with a non-zero delta are listed; every other category stays at its inventory count.

| Category | Staging before | Delta | Expected after |
|---|---:|---:|---:|
| Appliances | 33 | -2 | 31 |
| Baby Care | 2 | +1 | 3 |
| Books & Stationery | 509 | -3 | 506 |
| Computer Accessories | 5,278 | +9 | 5,287 |
| Fashion Accessories | 3,283 | -2 | 3,281 |
| Footwear | 1,151 | -3 | 1,148 |
| Headphones | 732 | -2 | 730 |
| Home & Kitchen | 592 | +2 | 594 |
| Laptops | 17,031 | +3 | 17,034 |
| Other | 1,128 | -6 | 1,122 |
| Other Electronics | 153 | +11 | 164 |
| Services & Plans | 130 | -1 | 129 |
| Smartphones | 1,408 | +2 | 1,410 |
| Smartwatches | 272 | +2 | 274 |
| Sports & Fitness | 36 | -4 | 32 |
| Tools & Hardware | 2 | +1 | 3 |
| Toys & Games | 33 | -8 | 25 |
| **Total** | **45,650** | **0** | **45,650** |

## Candidate changes (record-by-record)

| Record ID | Current | Candidate | Reason |
|---|---|---|---|
| 62489384e30e78adc64fffeb | Appliances/Air Conditioners | Home & Kitchen/Appliance Accessories | remote holder/stand is an appliance accessory, not an air conditioner |
| 2321252ea56d0e07c07615f0 | Appliances/Air Conditioners | Home & Kitchen/Appliance Accessories | replacement/compatible remote is an accessory, not the appliance |
| 27809ac7ba11bfbdcaaabf9f | Beauty & Personal Care/Diapers & Wipes | Baby Care/Diapers | diapers belong to canonical Baby Care |
| cccf8b9ea01a713426376085 | Beauty & Personal Care/Makeup | Computer Accessories/Photography Accessories | LED ring light is a photography accessory, not makeup |
| a63863382e972a73cdead128 | Books & Stationery/Stationery | Computer Accessories/Stylus | digital stylus/accessory, not stationery |
| f1eac08b0fe36062f4e5408a | Books & Stationery/Stationery | Computer Accessories/Stylus | digital stylus/accessory, not stationery |
| 4affd44a71db857d23fbbb9b | Books & Stationery/Stationery | Computer Accessories/Stylus | digital stylus/accessory, not stationery |
| b28d8532da0b82ff52ccf79b | Clothing/Jeans | Fashion Accessories/Bags | backpack/bag is the primary object; brand word and carried-device word are not the product type |
| 53d3afbbb2e10c9bef5e8073 | Computer Accessories/Device Accessories | Laptops/Laptops | genuine laptop (model/noun with spec evidence) |
| 27f1e1fa4b3eb4d1cf5f1412 | Computer Accessories/Storage Devices | Laptops/Laptops | genuine laptop (model/noun with spec evidence) |
| 5e903f3bdd297ee00187df24 | Computer Accessories/Speakers | Laptops/Laptops | genuine laptop (model/noun with spec evidence) |
| a76c15aecc7f52b4e1f6a4a6 | Fashion Accessories/Jewellery | Other Electronics/Counters | electronic tally counter, not a fashion accessory |
| 2c9db9fb41070225e9dadf1e | Fashion Accessories/Other Fashion | Beauty & Personal Care/Skincare | face wash/mask is personal care, not a fashion accessory |
| 0546d89b61e504659c367677 | Fashion Accessories/Other Fashion | Beauty & Personal Care/Skincare | face wash/mask is personal care, not a fashion accessory |
| d9ca59c45a0f13f95fd2c184 | Fashion Accessories/Other Fashion | Clothing/Innerwear | underwear/trunks are clothing, not fashion accessories |
| 207d3d65300a0f68f7b1d85c | Fashion Accessories/Other Fashion | Smartwatches/Smartwatches | genuine smartwatch/fitness wearable |
| 2ac47fca117acd1576fac72c | Fashion Accessories/Other Fashion | Smartwatches/Smartwatches | genuine smartwatch/fitness wearable |
| 80e40f7f512a93b3a7284f86 | Footwear/Shoes | Fashion Accessories/Footwear Accessories | shoe liner/insole/care item, not footwear |
| 091e82bc10cbd2f1504cc413 | Footwear/Shoes | Fashion Accessories/Footwear Accessories | shoe liner/insole/care item, not footwear |
| 8abf31b5013a904ffe0b64db | Footwear/Shoes | Fashion Accessories/Footwear Accessories | shoe liner/insole/care item, not footwear |
| 2254fa7f87f4fde1ccd48406 | Furniture/Sofas | Furniture/Lap Desks | lapdesk is the primary object; couch/sofa is use context |
| 25b804d35a73ef89451eb107 | Headphones/Earphones | Computer Accessories/Device Accessories | gadget-organizer pouch/case, not earphones |
| fb4a55d3ea84cb100aaa1fb6 | Headphones/Headphones | Computer Accessories/Monitors | monitor is the primary object; headphone output is a feature |
| 3742d13e81ced7a82dfcf058 | Other/Unclassified | Tools & Hardware/Adhesives | adhesive/glue is the primary product |
| a02a34ac95a2fee9e37994d3 | Other/Unclassified | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| a45aec3ca5df9acf42559580 | Other/Unclassified | Other Electronics/Landline Phones | landline/corded phone, not a smartphone |
| b4e17ff57f3fa636b979df82 | Other/Unclassified | Computer Accessories/Device Accessories | phone cooler is a phone accessory |
| 7de8f9fc8c1f3f55b43a84c6 | Other/Unclassified | Other Electronics/Desktops | desktop computer (no Desktops category in the 27) |
| 0423dafd4c51d41d62f31797 | Other/Unclassified | Other Electronics/Desktops | desktop computer (no Desktops category in the 27) |
| b2dea17937b2f9e13ba491fb | Services & Plans/Protection Plans | Computer Accessories/Printers | physical printer, even when a warranty is included |
| 07b1838d7ac72d3d3a93c4a8 | Smartphones/Smartphones | Computer Accessories/Watch Accessories | watch strap/band/charger/case is an accessory, not a watch |
| 20991c84a07de6201d4e6244 | Sports & Fitness/Sports & Fitness | Computer Accessories/Cooling Fans | PC case fan is computer hardware, not sports/fitness |
| 403b65b48d1d848aae1f69a6 | Sports & Fitness/Sports & Fitness | Smartphones/Smartphones | genuine smartphone model with spec evidence; esports/sports wording is a feature, not the type |
| 8c44b0fff6bbf220e3cd48da | Sports & Fitness/Sports & Fitness | Smartphones/Smartphones | genuine smartphone model with spec evidence; esports/sports wording is a feature, not the type |
| db268389fb84bb8405009579 | Sports & Fitness/Sports & Fitness | Smartphones/Smartphones | genuine smartphone model with spec evidence; esports/sports wording is a feature, not the type |
| aaa6ff3b5bba343bd13dbb3f | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| c98cc0f10c97eb26bb5df3a0 | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| 0002ecaafa525210fc5c629d | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| 0599911238f500c65fe51dde | Toys & Games/Toys & Games | Computer Accessories/Gaming Accessories | gaming finger sleeve is a gaming accessory, not a toy/game |
| 780a3ef7052b260a0cd27ca8 | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| 759298f1aaa0d95f9f865c03 | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |
| 0acc5b23b80670594f462853 | Toys & Games/Toys & Games | Computer Accessories/Capture Cards | video capture card is gaming hardware, not a toy/game |
| 2fb044fbe572e473d7d54035 | Toys & Games/Toys & Games | Other Electronics/Batteries | batteries are the primary product, not toys/games |

## Migration impact, backup/rollback, approval gate

- Impact if approved: only high-confidence candidate rows change category/type; uncertain rows move to the classification review queue and out of strict recommendations; ₹1/implausible prices and quarantined spec fields stay preserved as raw evidence, flagged, never repriced or guess-corrected. Original IDs, sources and raw values are retained for every row.
- Backup: take a full staging DB snapshot/export (and record its checksum + row counts per category) before any write; keep the pre-migration manifest JSON alongside it. The dry-run SQL also snapshots product_classifications/categories/subcategories/departments into `*_backup_20261230` tables inside the transaction (failing if they already exist, so a prior backup is never overwritten).
- Rollback: restore the snapshot, or replay the manifest in reverse (candidate -> current per record ID); verify per-category counts match the pre-migration counts exactly before reopening traffic. The rollback SQL derives the restored subcategory_id with the taxonomy classify() rule; rows whose original subcategory differed must be restored from the backup snapshot table instead (exact).
- **Owner-approval gate: NO production (or staging) data change without separate explicit owner approval of this manifest, the error metrics below, and the backup/rollback plan.** This document and script perform no writes. The generated SQL is guarded dry-run (transaction aborted by a RAISE) unless regenerated with `--i-have-owner-approval`; even then the script never connects to a database -- a human runs the file or nobody does.
- Dry-run SQL: per-record UPDATEs on product_classifications (category_id/subcategory_id/product_type/product_type_key, slug ids per backend/master.py ident() + taxonomy classify()), each guarded on the expected current category_id, with preflight/post-check count assertions against the expected counts above and a read-only verification block. fingerprint (name/currency hash) is unaffected; attributes_json is untouched and needs a category-attribute review after any reclassification.
- Generated dry-run SQL: `docs/CATALOG_MIGRATION_DRY_RUN_2026-12-30.sql` (guarded dry-run; running it changes nothing)
- Generated rollback SQL: `docs/CATALOG_MIGRATION_ROLLBACK_2026-12-30.sql`

## Error-metrics method (stratified human sample)

- Draw a stratified random sample by category x candidate-action (change / uncertain / unchanged) x source dataset, minimum 30 rows per stratum or all rows if fewer; two reviewers label primary-item identity blind to the candidate; disagreements adjudicated.
- Report per-stratum precision of candidate changes, false-change rate on unchanged rows, and uncertain-queue purity, each with Wilson 95% intervals; weight back to the full catalog only with the stratum sizes stated. Target: cross-category leakage = 0 on confirmed fixtures before any migration.
- Never claim manual verification of all records: only the sample is human-reviewed; the rest is machine validation.

## Repeated fingerprints / dedupe assessment

- Audit evidence: 45,650 staging rows, 43,685 within-category distinct fingerprints, 1,965 repeated-fingerprint rows (not necessarily exact duplicates).
- Fingerprint definition (backend/master.py): a normalized identity hash over the classified product (name/brand/category/type evidence) used to count distinct products; colour variants of one product share a shortlist slot via backend.identity.variant_key.
- Dedupe rule: same fingerprint + same price/specs = duplicate candidate for review (keep one canonical row, preserve the rest as provenance); same fingerprint differing only by colour = variant, keep both, show one slot; same fingerprint differing by size/storage/model = distinct products, never merged. No row is deleted by this manifest.

## Missing-data honesty

- Staging: 6,362 missing brands, 36,432 missing ratings, review count missing for all 45,650 rows, ten ₹1 historical prices. Missing is unknown, not zero: no brand, rating, review count, spec or price is fabricated, and ₹1 rows are flagged, not repriced.
- Six categories had zero normalized attributes in staging (Automotive, Baby Care, Services & Plans, Sports & Fitness, Tools & Hardware, Toys & Games); backend/category_schemas.py defines their explicit attribute contracts and marks them supported=False until attributes are populated.
