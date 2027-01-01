-- Isolated offline historical imports. These are not live offers or verified availability.
CREATE TABLE IF NOT EXISTS retailer_archive_sources_v45 (
 source_id TEXT PRIMARY KEY, source_url TEXT NOT NULL, license TEXT NOT NULL,
 published_on TEXT NOT NULL, archive_sha256 TEXT NOT NULL, rights_note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS retailer_archive_variants_v45 (
 source_id TEXT NOT NULL REFERENCES retailer_archive_sources_v45(source_id),
 variant_key TEXT NOT NULL, category TEXT NOT NULL CHECK(category IN ('Smartphones','Laptops')),
 external_id TEXT, name TEXT NOT NULL, brand TEXT, model TEXT, colour TEXT, ram TEXT, storage TEXT,
 historical_price DOUBLE PRECISION CHECK(historical_price>0), original_price DOUBLE PRECISION CHECK(original_price>0),
 currency TEXT NOT NULL CHECK(currency='INR'), product_url TEXT,
 PRIMARY KEY(source_id,variant_key)
);
CREATE INDEX IF NOT EXISTS retailer_archive_variants_category_v45 ON retailer_archive_variants_v45(category,brand);
