-- ShopSmart AI catalog rollback -- generated 2026-12-30 by
-- scripts/catalog_change_manifest.py from audit evidence.
-- Candidate rows: 43 (validated sample only; NOT
-- an all-record migration and NOT extrapolated).
-- Dialect: PostgreSQL (staging). The generator never connects
-- to or writes any database; a human runs this file or nobody
-- does. fingerprint is a name/currency hash (backend/master.py)
-- so it is unaffected; attributes_json is left untouched and
-- may need a category-attribute review after reclassification.
-- DRY-RUN ONLY: no owner approval was asserted. The guard
-- below aborts the transaction immediately, so running
-- this file changes nothing. Regenerate with
-- --i-have-owner-approval only after explicit owner
-- approval of the manifest, metrics and rollback plan.

BEGIN;
DO $$ BEGIN RAISE EXCEPTION 'DRY-RUN ONLY: catalog rollback requires explicit owner approval; regenerate with --i-have-owner-approval after approval. Nothing was changed.'; END $$;
-- Everything below is unreachable in dry-run mode: the RAISE
-- aborts this transaction, and later statements error until
-- the ROLLBACK at the end of the transaction block.

-- Preflight: every candidate row is in its candidate category
-- (i.e. the forward migration actually ran).
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications pc
  JOIN (VALUES
    ('62489384e30e78adc64fffeb', 'home-kitchen'),
    ('2321252ea56d0e07c07615f0', 'home-kitchen'),
    ('27809ac7ba11bfbdcaaabf9f', 'baby-care'),
    ('cccf8b9ea01a713426376085', 'computer-accessories'),
    ('a63863382e972a73cdead128', 'computer-accessories'),
    ('f1eac08b0fe36062f4e5408a', 'computer-accessories'),
    ('4affd44a71db857d23fbbb9b', 'computer-accessories'),
    ('b28d8532da0b82ff52ccf79b', 'fashion-accessories'),
    ('53d3afbbb2e10c9bef5e8073', 'laptops'),
    ('27f1e1fa4b3eb4d1cf5f1412', 'laptops'),
    ('5e903f3bdd297ee00187df24', 'laptops'),
    ('a76c15aecc7f52b4e1f6a4a6', 'other-electronics'),
    ('2c9db9fb41070225e9dadf1e', 'beauty-personal-care'),
    ('0546d89b61e504659c367677', 'beauty-personal-care'),
    ('d9ca59c45a0f13f95fd2c184', 'clothing'),
    ('207d3d65300a0f68f7b1d85c', 'smartwatches'),
    ('2ac47fca117acd1576fac72c', 'smartwatches'),
    ('80e40f7f512a93b3a7284f86', 'fashion-accessories'),
    ('091e82bc10cbd2f1504cc413', 'fashion-accessories'),
    ('8abf31b5013a904ffe0b64db', 'fashion-accessories'),
    ('2254fa7f87f4fde1ccd48406', 'furniture'),
    ('25b804d35a73ef89451eb107', 'computer-accessories'),
    ('fb4a55d3ea84cb100aaa1fb6', 'computer-accessories'),
    ('3742d13e81ced7a82dfcf058', 'tools-hardware'),
    ('a02a34ac95a2fee9e37994d3', 'other-electronics'),
    ('a45aec3ca5df9acf42559580', 'other-electronics'),
    ('b4e17ff57f3fa636b979df82', 'computer-accessories'),
    ('7de8f9fc8c1f3f55b43a84c6', 'other-electronics'),
    ('0423dafd4c51d41d62f31797', 'other-electronics'),
    ('b2dea17937b2f9e13ba491fb', 'computer-accessories'),
    ('07b1838d7ac72d3d3a93c4a8', 'computer-accessories'),
    ('20991c84a07de6201d4e6244', 'computer-accessories'),
    ('403b65b48d1d848aae1f69a6', 'smartphones'),
    ('8c44b0fff6bbf220e3cd48da', 'smartphones'),
    ('db268389fb84bb8405009579', 'smartphones'),
    ('aaa6ff3b5bba343bd13dbb3f', 'other-electronics'),
    ('c98cc0f10c97eb26bb5df3a0', 'other-electronics'),
    ('0002ecaafa525210fc5c629d', 'other-electronics'),
    ('0599911238f500c65fe51dde', 'computer-accessories'),
    ('780a3ef7052b260a0cd27ca8', 'other-electronics'),
    ('759298f1aaa0d95f9f865c03', 'other-electronics'),
    ('0acc5b23b80670594f462853', 'computer-accessories'),
    ('2fb044fbe572e473d7d54035', 'other-electronics')
  ) AS expected(product_id, category_id)
    ON expected.product_id = pc.product_id
   AND expected.category_id = pc.category_id;
  IF n <> 43 THEN RAISE EXCEPTION 'rollback preflight: expected ' || 43 || ' candidate rows in expected category, found ' || n; END IF;
END $$;

-- Taxonomy rows the current side needs (FK targets).
INSERT INTO departments (id, name) VALUES ('beauty-wellness', 'Beauty & Wellness') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('books-office', 'Books & Office') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('electronics', 'Electronics') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('fashion', 'Fashion') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('home-living', 'Home & Living') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('other', 'Other') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('services', 'Services') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('sports-outdoors', 'Sports & Outdoors') ON CONFLICT (id) DO NOTHING;
INSERT INTO departments (id, name) VALUES ('toys-games', 'Toys & Games') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('appliances', 'home-living', 'Appliances') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('beauty-personal-care', 'beauty-wellness', 'Beauty & Personal Care') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('books-stationery', 'books-office', 'Books & Stationery') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('clothing', 'fashion', 'Clothing') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('computer-accessories', 'electronics', 'Computer Accessories') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('fashion-accessories', 'fashion', 'Fashion Accessories') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('footwear', 'fashion', 'Footwear') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('furniture', 'home-living', 'Furniture') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('headphones', 'electronics', 'Headphones') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('other', 'other', 'Other') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('services-plans', 'services', 'Services & Plans') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('smartphones', 'electronics', 'Smartphones') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('sports-fitness', 'sports-outdoors', 'Sports & Fitness') ON CONFLICT (id) DO NOTHING;
INSERT INTO categories (id, department_id, name) VALUES ('toys-games', 'toys-games', 'Toys & Games') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('appliances--air-conditioners', 'appliances', 'Air Conditioners') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('beauty-personal-care--diapers-wipes', 'beauty-personal-care', 'Diapers & Wipes') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('beauty-personal-care--makeup', 'beauty-personal-care', 'Makeup') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('books-stationery--stationery', 'books-stationery', 'Stationery') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('clothing--jeans', 'clothing', 'Jeans') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('computer-accessories--device-accessories', 'computer-accessories', 'Device Accessories') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('computer-accessories--speakers', 'computer-accessories', 'Speakers') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('computer-accessories--storage-devices', 'computer-accessories', 'Storage Devices') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('fashion-accessories--jewellery', 'fashion-accessories', 'Jewellery') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('fashion-accessories--other-fashion', 'fashion-accessories', 'Other Fashion') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('footwear--shoes', 'footwear', 'Shoes') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('furniture--sofas', 'furniture', 'Sofas') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('headphones--earphones', 'headphones', 'Earphones') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('headphones--personal-audio', 'headphones', 'Personal Audio') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('other--unclassified', 'other', 'Unclassified') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('services-plans--protection-plans', 'services-plans', 'Protection Plans') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('smartphones--mobile-phones', 'smartphones', 'Mobile Phones') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('sports-fitness--sports-fitness', 'sports-fitness', 'Sports & Fitness') ON CONFLICT (id) DO NOTHING;
INSERT INTO subcategories (id, category_id, name) VALUES ('toys-games--toys-games', 'toys-games', 'Toys & Games') ON CONFLICT (id) DO NOTHING;
-- Per-record reversal, each guarded on the candidate
-- category_id. NOTE: the restored subcategory_id is
-- derived with the classify() rule; if a row originally
-- carried a different subcategory, restore that row from
-- product_classifications_backup_20261230 instead.
-- 62489384e30e78adc64fffeb: Home & Kitchen/Appliance Accessories -> Appliances/Air Conditioners
UPDATE product_classifications SET category_id = 'appliances', subcategory_id = 'appliances--air-conditioners', product_type = 'Air Conditioners', product_type_key = 'air conditioners' WHERE product_id = '62489384e30e78adc64fffeb' AND category_id = 'home-kitchen';
-- 2321252ea56d0e07c07615f0: Home & Kitchen/Appliance Accessories -> Appliances/Air Conditioners
UPDATE product_classifications SET category_id = 'appliances', subcategory_id = 'appliances--air-conditioners', product_type = 'Air Conditioners', product_type_key = 'air conditioners' WHERE product_id = '2321252ea56d0e07c07615f0' AND category_id = 'home-kitchen';
-- 27809ac7ba11bfbdcaaabf9f: Baby Care/Diapers -> Beauty & Personal Care/Diapers & Wipes
UPDATE product_classifications SET category_id = 'beauty-personal-care', subcategory_id = 'beauty-personal-care--diapers-wipes', product_type = 'Diapers & Wipes', product_type_key = 'diapers & wipes' WHERE product_id = '27809ac7ba11bfbdcaaabf9f' AND category_id = 'baby-care';
-- cccf8b9ea01a713426376085: Computer Accessories/Photography Accessories -> Beauty & Personal Care/Makeup
UPDATE product_classifications SET category_id = 'beauty-personal-care', subcategory_id = 'beauty-personal-care--makeup', product_type = 'Makeup', product_type_key = 'makeup' WHERE product_id = 'cccf8b9ea01a713426376085' AND category_id = 'computer-accessories';
-- a63863382e972a73cdead128: Computer Accessories/Stylus -> Books & Stationery/Stationery
UPDATE product_classifications SET category_id = 'books-stationery', subcategory_id = 'books-stationery--stationery', product_type = 'Stationery', product_type_key = 'stationery' WHERE product_id = 'a63863382e972a73cdead128' AND category_id = 'computer-accessories';
-- f1eac08b0fe36062f4e5408a: Computer Accessories/Stylus -> Books & Stationery/Stationery
UPDATE product_classifications SET category_id = 'books-stationery', subcategory_id = 'books-stationery--stationery', product_type = 'Stationery', product_type_key = 'stationery' WHERE product_id = 'f1eac08b0fe36062f4e5408a' AND category_id = 'computer-accessories';
-- 4affd44a71db857d23fbbb9b: Computer Accessories/Stylus -> Books & Stationery/Stationery
UPDATE product_classifications SET category_id = 'books-stationery', subcategory_id = 'books-stationery--stationery', product_type = 'Stationery', product_type_key = 'stationery' WHERE product_id = '4affd44a71db857d23fbbb9b' AND category_id = 'computer-accessories';
-- b28d8532da0b82ff52ccf79b: Fashion Accessories/Bags -> Clothing/Jeans
UPDATE product_classifications SET category_id = 'clothing', subcategory_id = 'clothing--jeans', product_type = 'Jeans', product_type_key = 'jeans' WHERE product_id = 'b28d8532da0b82ff52ccf79b' AND category_id = 'fashion-accessories';
-- 53d3afbbb2e10c9bef5e8073: Laptops/Laptops -> Computer Accessories/Device Accessories
UPDATE product_classifications SET category_id = 'computer-accessories', subcategory_id = 'computer-accessories--device-accessories', product_type = 'Device Accessories', product_type_key = 'device accessories' WHERE product_id = '53d3afbbb2e10c9bef5e8073' AND category_id = 'laptops';
-- 27f1e1fa4b3eb4d1cf5f1412: Laptops/Laptops -> Computer Accessories/Storage Devices
UPDATE product_classifications SET category_id = 'computer-accessories', subcategory_id = 'computer-accessories--storage-devices', product_type = 'Storage Devices', product_type_key = 'storage devices' WHERE product_id = '27f1e1fa4b3eb4d1cf5f1412' AND category_id = 'laptops';
-- 5e903f3bdd297ee00187df24: Laptops/Laptops -> Computer Accessories/Speakers
UPDATE product_classifications SET category_id = 'computer-accessories', subcategory_id = 'computer-accessories--speakers', product_type = 'Speakers', product_type_key = 'speakers' WHERE product_id = '5e903f3bdd297ee00187df24' AND category_id = 'laptops';
-- a76c15aecc7f52b4e1f6a4a6: Other Electronics/Counters -> Fashion Accessories/Jewellery
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--jewellery', product_type = 'Jewellery', product_type_key = 'jewellery' WHERE product_id = 'a76c15aecc7f52b4e1f6a4a6' AND category_id = 'other-electronics';
-- 2c9db9fb41070225e9dadf1e: Beauty & Personal Care/Skincare -> Fashion Accessories/Other Fashion
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--other-fashion', product_type = 'Other Fashion', product_type_key = 'other fashion' WHERE product_id = '2c9db9fb41070225e9dadf1e' AND category_id = 'beauty-personal-care';
-- 0546d89b61e504659c367677: Beauty & Personal Care/Skincare -> Fashion Accessories/Other Fashion
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--other-fashion', product_type = 'Other Fashion', product_type_key = 'other fashion' WHERE product_id = '0546d89b61e504659c367677' AND category_id = 'beauty-personal-care';
-- d9ca59c45a0f13f95fd2c184: Clothing/Innerwear -> Fashion Accessories/Other Fashion
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--other-fashion', product_type = 'Other Fashion', product_type_key = 'other fashion' WHERE product_id = 'd9ca59c45a0f13f95fd2c184' AND category_id = 'clothing';
-- 207d3d65300a0f68f7b1d85c: Smartwatches/Smartwatches -> Fashion Accessories/Other Fashion
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--other-fashion', product_type = 'Other Fashion', product_type_key = 'other fashion' WHERE product_id = '207d3d65300a0f68f7b1d85c' AND category_id = 'smartwatches';
-- 2ac47fca117acd1576fac72c: Smartwatches/Smartwatches -> Fashion Accessories/Other Fashion
UPDATE product_classifications SET category_id = 'fashion-accessories', subcategory_id = 'fashion-accessories--other-fashion', product_type = 'Other Fashion', product_type_key = 'other fashion' WHERE product_id = '2ac47fca117acd1576fac72c' AND category_id = 'smartwatches';
-- 80e40f7f512a93b3a7284f86: Fashion Accessories/Footwear Accessories -> Footwear/Shoes
UPDATE product_classifications SET category_id = 'footwear', subcategory_id = 'footwear--shoes', product_type = 'Shoes', product_type_key = 'shoes' WHERE product_id = '80e40f7f512a93b3a7284f86' AND category_id = 'fashion-accessories';
-- 091e82bc10cbd2f1504cc413: Fashion Accessories/Footwear Accessories -> Footwear/Shoes
UPDATE product_classifications SET category_id = 'footwear', subcategory_id = 'footwear--shoes', product_type = 'Shoes', product_type_key = 'shoes' WHERE product_id = '091e82bc10cbd2f1504cc413' AND category_id = 'fashion-accessories';
-- 8abf31b5013a904ffe0b64db: Fashion Accessories/Footwear Accessories -> Footwear/Shoes
UPDATE product_classifications SET category_id = 'footwear', subcategory_id = 'footwear--shoes', product_type = 'Shoes', product_type_key = 'shoes' WHERE product_id = '8abf31b5013a904ffe0b64db' AND category_id = 'fashion-accessories';
-- 2254fa7f87f4fde1ccd48406: Furniture/Lap Desks -> Furniture/Sofas
UPDATE product_classifications SET category_id = 'furniture', subcategory_id = 'furniture--sofas', product_type = 'Sofas', product_type_key = 'sofas' WHERE product_id = '2254fa7f87f4fde1ccd48406' AND category_id = 'furniture';
-- 25b804d35a73ef89451eb107: Computer Accessories/Device Accessories -> Headphones/Earphones
UPDATE product_classifications SET category_id = 'headphones', subcategory_id = 'headphones--earphones', product_type = 'Earphones', product_type_key = 'earphones' WHERE product_id = '25b804d35a73ef89451eb107' AND category_id = 'computer-accessories';
-- fb4a55d3ea84cb100aaa1fb6: Computer Accessories/Monitors -> Headphones/Headphones
UPDATE product_classifications SET category_id = 'headphones', subcategory_id = 'headphones--personal-audio', product_type = 'Headphones', product_type_key = 'headphones' WHERE product_id = 'fb4a55d3ea84cb100aaa1fb6' AND category_id = 'computer-accessories';
-- 3742d13e81ced7a82dfcf058: Tools & Hardware/Adhesives -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = '3742d13e81ced7a82dfcf058' AND category_id = 'tools-hardware';
-- a02a34ac95a2fee9e37994d3: Other Electronics/Batteries -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = 'a02a34ac95a2fee9e37994d3' AND category_id = 'other-electronics';
-- a45aec3ca5df9acf42559580: Other Electronics/Landline Phones -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = 'a45aec3ca5df9acf42559580' AND category_id = 'other-electronics';
-- b4e17ff57f3fa636b979df82: Computer Accessories/Device Accessories -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = 'b4e17ff57f3fa636b979df82' AND category_id = 'computer-accessories';
-- 7de8f9fc8c1f3f55b43a84c6: Other Electronics/Desktops -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = '7de8f9fc8c1f3f55b43a84c6' AND category_id = 'other-electronics';
-- 0423dafd4c51d41d62f31797: Other Electronics/Desktops -> Other/Unclassified
UPDATE product_classifications SET category_id = 'other', subcategory_id = 'other--unclassified', product_type = 'Unclassified', product_type_key = 'unclassified' WHERE product_id = '0423dafd4c51d41d62f31797' AND category_id = 'other-electronics';
-- b2dea17937b2f9e13ba491fb: Computer Accessories/Printers -> Services & Plans/Protection Plans
UPDATE product_classifications SET category_id = 'services-plans', subcategory_id = 'services-plans--protection-plans', product_type = 'Protection Plans', product_type_key = 'protection plans' WHERE product_id = 'b2dea17937b2f9e13ba491fb' AND category_id = 'computer-accessories';
-- 07b1838d7ac72d3d3a93c4a8: Computer Accessories/Watch Accessories -> Smartphones/Smartphones
UPDATE product_classifications SET category_id = 'smartphones', subcategory_id = 'smartphones--mobile-phones', product_type = 'Smartphones', product_type_key = 'smartphones' WHERE product_id = '07b1838d7ac72d3d3a93c4a8' AND category_id = 'computer-accessories';
-- 20991c84a07de6201d4e6244: Computer Accessories/Cooling Fans -> Sports & Fitness/Sports & Fitness
UPDATE product_classifications SET category_id = 'sports-fitness', subcategory_id = 'sports-fitness--sports-fitness', product_type = 'Sports & Fitness', product_type_key = 'sports & fitness' WHERE product_id = '20991c84a07de6201d4e6244' AND category_id = 'computer-accessories';
-- 403b65b48d1d848aae1f69a6: Smartphones/Smartphones -> Sports & Fitness/Sports & Fitness
UPDATE product_classifications SET category_id = 'sports-fitness', subcategory_id = 'sports-fitness--sports-fitness', product_type = 'Sports & Fitness', product_type_key = 'sports & fitness' WHERE product_id = '403b65b48d1d848aae1f69a6' AND category_id = 'smartphones';
-- 8c44b0fff6bbf220e3cd48da: Smartphones/Smartphones -> Sports & Fitness/Sports & Fitness
UPDATE product_classifications SET category_id = 'sports-fitness', subcategory_id = 'sports-fitness--sports-fitness', product_type = 'Sports & Fitness', product_type_key = 'sports & fitness' WHERE product_id = '8c44b0fff6bbf220e3cd48da' AND category_id = 'smartphones';
-- db268389fb84bb8405009579: Smartphones/Smartphones -> Sports & Fitness/Sports & Fitness
UPDATE product_classifications SET category_id = 'sports-fitness', subcategory_id = 'sports-fitness--sports-fitness', product_type = 'Sports & Fitness', product_type_key = 'sports & fitness' WHERE product_id = 'db268389fb84bb8405009579' AND category_id = 'smartphones';
-- aaa6ff3b5bba343bd13dbb3f: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = 'aaa6ff3b5bba343bd13dbb3f' AND category_id = 'other-electronics';
-- c98cc0f10c97eb26bb5df3a0: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = 'c98cc0f10c97eb26bb5df3a0' AND category_id = 'other-electronics';
-- 0002ecaafa525210fc5c629d: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '0002ecaafa525210fc5c629d' AND category_id = 'other-electronics';
-- 0599911238f500c65fe51dde: Computer Accessories/Gaming Accessories -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '0599911238f500c65fe51dde' AND category_id = 'computer-accessories';
-- 780a3ef7052b260a0cd27ca8: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '780a3ef7052b260a0cd27ca8' AND category_id = 'other-electronics';
-- 759298f1aaa0d95f9f865c03: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '759298f1aaa0d95f9f865c03' AND category_id = 'other-electronics';
-- 0acc5b23b80670594f462853: Computer Accessories/Capture Cards -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '0acc5b23b80670594f462853' AND category_id = 'computer-accessories';
-- 2fb044fbe572e473d7d54035: Other Electronics/Batteries -> Toys & Games/Toys & Games
UPDATE product_classifications SET category_id = 'toys-games', subcategory_id = 'toys-games--toys-games', product_type = 'Toys & Games', product_type_key = 'toys & games' WHERE product_id = '2fb044fbe572e473d7d54035' AND category_id = 'other-electronics';
-- Post-check: all rows back in their current category.
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications pc
  JOIN (VALUES
    ('62489384e30e78adc64fffeb', 'appliances'),
    ('2321252ea56d0e07c07615f0', 'appliances'),
    ('27809ac7ba11bfbdcaaabf9f', 'beauty-personal-care'),
    ('cccf8b9ea01a713426376085', 'beauty-personal-care'),
    ('a63863382e972a73cdead128', 'books-stationery'),
    ('f1eac08b0fe36062f4e5408a', 'books-stationery'),
    ('4affd44a71db857d23fbbb9b', 'books-stationery'),
    ('b28d8532da0b82ff52ccf79b', 'clothing'),
    ('53d3afbbb2e10c9bef5e8073', 'computer-accessories'),
    ('27f1e1fa4b3eb4d1cf5f1412', 'computer-accessories'),
    ('5e903f3bdd297ee00187df24', 'computer-accessories'),
    ('a76c15aecc7f52b4e1f6a4a6', 'fashion-accessories'),
    ('2c9db9fb41070225e9dadf1e', 'fashion-accessories'),
    ('0546d89b61e504659c367677', 'fashion-accessories'),
    ('d9ca59c45a0f13f95fd2c184', 'fashion-accessories'),
    ('207d3d65300a0f68f7b1d85c', 'fashion-accessories'),
    ('2ac47fca117acd1576fac72c', 'fashion-accessories'),
    ('80e40f7f512a93b3a7284f86', 'footwear'),
    ('091e82bc10cbd2f1504cc413', 'footwear'),
    ('8abf31b5013a904ffe0b64db', 'footwear'),
    ('2254fa7f87f4fde1ccd48406', 'furniture'),
    ('25b804d35a73ef89451eb107', 'headphones'),
    ('fb4a55d3ea84cb100aaa1fb6', 'headphones'),
    ('3742d13e81ced7a82dfcf058', 'other'),
    ('a02a34ac95a2fee9e37994d3', 'other'),
    ('a45aec3ca5df9acf42559580', 'other'),
    ('b4e17ff57f3fa636b979df82', 'other'),
    ('7de8f9fc8c1f3f55b43a84c6', 'other'),
    ('0423dafd4c51d41d62f31797', 'other'),
    ('b2dea17937b2f9e13ba491fb', 'services-plans'),
    ('07b1838d7ac72d3d3a93c4a8', 'smartphones'),
    ('20991c84a07de6201d4e6244', 'sports-fitness'),
    ('403b65b48d1d848aae1f69a6', 'sports-fitness'),
    ('8c44b0fff6bbf220e3cd48da', 'sports-fitness'),
    ('db268389fb84bb8405009579', 'sports-fitness'),
    ('aaa6ff3b5bba343bd13dbb3f', 'toys-games'),
    ('c98cc0f10c97eb26bb5df3a0', 'toys-games'),
    ('0002ecaafa525210fc5c629d', 'toys-games'),
    ('0599911238f500c65fe51dde', 'toys-games'),
    ('780a3ef7052b260a0cd27ca8', 'toys-games'),
    ('759298f1aaa0d95f9f865c03', 'toys-games'),
    ('0acc5b23b80670594f462853', 'toys-games'),
    ('2fb044fbe572e473d7d54035', 'toys-games')
  ) AS expected(product_id, category_id)
    ON expected.product_id = pc.product_id
   AND expected.category_id = pc.category_id;
  IF n <> 43 THEN RAISE EXCEPTION 'rollback post-check: expected ' || 43 || ' candidate rows in expected category, found ' || n; END IF;
END $$;

-- Counts must be back to the pre-migration aggregate.
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'appliances';
  IF n <> 33 THEN RAISE EXCEPTION 'rollback count: category Appliances (appliances) expected ' || 33 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'baby-care';
  IF n <> 2 THEN RAISE EXCEPTION 'rollback count: category Baby Care (baby-care) expected ' || 2 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'books-stationery';
  IF n <> 509 THEN RAISE EXCEPTION 'rollback count: category Books & Stationery (books-stationery) expected ' || 509 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'computer-accessories';
  IF n <> 5278 THEN RAISE EXCEPTION 'rollback count: category Computer Accessories (computer-accessories) expected ' || 5278 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'fashion-accessories';
  IF n <> 3283 THEN RAISE EXCEPTION 'rollback count: category Fashion Accessories (fashion-accessories) expected ' || 3283 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'footwear';
  IF n <> 1151 THEN RAISE EXCEPTION 'rollback count: category Footwear (footwear) expected ' || 1151 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'headphones';
  IF n <> 732 THEN RAISE EXCEPTION 'rollback count: category Headphones (headphones) expected ' || 732 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'home-kitchen';
  IF n <> 592 THEN RAISE EXCEPTION 'rollback count: category Home & Kitchen (home-kitchen) expected ' || 592 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'laptops';
  IF n <> 17031 THEN RAISE EXCEPTION 'rollback count: category Laptops (laptops) expected ' || 17031 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'other';
  IF n <> 1128 THEN RAISE EXCEPTION 'rollback count: category Other (other) expected ' || 1128 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'other-electronics';
  IF n <> 153 THEN RAISE EXCEPTION 'rollback count: category Other Electronics (other-electronics) expected ' || 153 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'services-plans';
  IF n <> 130 THEN RAISE EXCEPTION 'rollback count: category Services & Plans (services-plans) expected ' || 130 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'smartphones';
  IF n <> 1408 THEN RAISE EXCEPTION 'rollback count: category Smartphones (smartphones) expected ' || 1408 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'smartwatches';
  IF n <> 272 THEN RAISE EXCEPTION 'rollback count: category Smartwatches (smartwatches) expected ' || 272 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'sports-fitness';
  IF n <> 36 THEN RAISE EXCEPTION 'rollback count: category Sports & Fitness (sports-fitness) expected ' || 36 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'tools-hardware';
  IF n <> 2 THEN RAISE EXCEPTION 'rollback count: category Tools & Hardware (tools-hardware) expected ' || 2 || ' rows, found ' || n; END IF;
END $$;
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM product_classifications WHERE category_id = 'toys-games';
  IF n <> 33 THEN RAISE EXCEPTION 'rollback count: category Toys & Games (toys-games) expected ' || 33 || ' rows, found ' || n; END IF;
END $$;

ROLLBACK;

-- Verification (read-only SELECTs; safe to run on their own).
-- Candidate rows in their original category:
SELECT pc.product_id, pc.category_id, pc.subcategory_id,
       pc.product_type, pc.product_type_key
FROM product_classifications pc
WHERE pc.product_id IN ('62489384e30e78adc64fffeb', '2321252ea56d0e07c07615f0', '27809ac7ba11bfbdcaaabf9f', 'cccf8b9ea01a713426376085', 'a63863382e972a73cdead128', 'f1eac08b0fe36062f4e5408a', '4affd44a71db857d23fbbb9b', 'b28d8532da0b82ff52ccf79b', '53d3afbbb2e10c9bef5e8073', '27f1e1fa4b3eb4d1cf5f1412', '5e903f3bdd297ee00187df24', 'a76c15aecc7f52b4e1f6a4a6', '2c9db9fb41070225e9dadf1e', '0546d89b61e504659c367677', 'd9ca59c45a0f13f95fd2c184', '207d3d65300a0f68f7b1d85c', '2ac47fca117acd1576fac72c', '80e40f7f512a93b3a7284f86', '091e82bc10cbd2f1504cc413', '8abf31b5013a904ffe0b64db', '2254fa7f87f4fde1ccd48406', '25b804d35a73ef89451eb107', 'fb4a55d3ea84cb100aaa1fb6', '3742d13e81ced7a82dfcf058', 'a02a34ac95a2fee9e37994d3', 'a45aec3ca5df9acf42559580', 'b4e17ff57f3fa636b979df82', '7de8f9fc8c1f3f55b43a84c6', '0423dafd4c51d41d62f31797', 'b2dea17937b2f9e13ba491fb', '07b1838d7ac72d3d3a93c4a8', '20991c84a07de6201d4e6244', '403b65b48d1d848aae1f69a6', '8c44b0fff6bbf220e3cd48da', 'db268389fb84bb8405009579', 'aaa6ff3b5bba343bd13dbb3f', 'c98cc0f10c97eb26bb5df3a0', '0002ecaafa525210fc5c629d', '0599911238f500c65fe51dde', '780a3ef7052b260a0cd27ca8', '759298f1aaa0d95f9f865c03', '0acc5b23b80670594f462853', '2fb044fbe572e473d7d54035')
ORDER BY pc.product_id;
-- Per-category counts vs expected pre-migration (aggregate +/- sample candidate deltas only):
SELECT c.name AS category, count(pc.product_id) AS rows
FROM categories c
LEFT JOIN product_classifications pc ON pc.category_id = c.id
GROUP BY c.name ORDER BY c.name;
-- expected Appliances: 33 (before 33, delta -2, after 31)
-- expected Baby Care: 2 (before 2, delta +1, after 3)
-- expected Books & Stationery: 509 (before 509, delta -3, after 506)
-- expected Computer Accessories: 5278 (before 5278, delta +9, after 5287)
-- expected Fashion Accessories: 3283 (before 3283, delta -2, after 3281)
-- expected Footwear: 1151 (before 1151, delta -3, after 1148)
-- expected Headphones: 732 (before 732, delta -2, after 730)
-- expected Home & Kitchen: 592 (before 592, delta +2, after 594)
-- expected Laptops: 17031 (before 17031, delta +3, after 17034)
-- expected Other: 1128 (before 1128, delta -6, after 1122)
-- expected Other Electronics: 153 (before 153, delta +11, after 164)
-- expected Services & Plans: 130 (before 130, delta -1, after 129)
-- expected Smartphones: 1408 (before 1408, delta +2, after 1410)
-- expected Smartwatches: 272 (before 272, delta +2, after 274)
-- expected Sports & Fitness: 36 (before 36, delta -4, after 32)
-- expected Tools & Hardware: 2 (before 2, delta +1, after 3)
-- expected Toys & Games: 33 (before 33, delta -8, after 25)
-- expected total classification rows: 45650 (unchanged by reclassification)
