-- Additive migration: existing products and account tables are preserved.
CREATE TABLE IF NOT EXISTS datasets (
 id TEXT PRIMARY KEY, source_url TEXT NOT NULL UNIQUE, author TEXT, dataset_name TEXT NOT NULL,
 license TEXT, snapshot TEXT, original_files TEXT NOT NULL, imported_at TEXT NOT NULL,
 quality_status TEXT NOT NULL, metadata_notes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS departments (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categories (id TEXT PRIMARY KEY, department_id TEXT NOT NULL REFERENCES departments(id), name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS subcategories (id TEXT PRIMARY KEY, category_id TEXT NOT NULL REFERENCES categories(id), name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS brands (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS product_classifications (
 product_id TEXT PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE,
 category_id TEXT NOT NULL REFERENCES categories(id), subcategory_id TEXT NOT NULL REFERENCES subcategories(id),
 product_type TEXT NOT NULL, product_type_key TEXT NOT NULL, brand_id TEXT REFERENCES brands(id),
 brand_evidence TEXT, fingerprint TEXT NOT NULL, attributes_json TEXT NOT NULL, metadata_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS product_variants (
 id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
 details TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attribute_definitions (id TEXT PRIMARY KEY, name TEXT NOT NULL, unit TEXT, value_type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS category_attributes (category_id TEXT NOT NULL REFERENCES categories(id), attribute_id TEXT NOT NULL REFERENCES attribute_definitions(id), PRIMARY KEY(category_id,attribute_id));
CREATE TABLE IF NOT EXISTS product_attribute_values (
 product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE, attribute_id TEXT NOT NULL REFERENCES attribute_definitions(id),
 value TEXT NOT NULL, value_key TEXT NOT NULL, numeric_value DOUBLE PRECISION, raw_value TEXT, evidence TEXT NOT NULL,
 PRIMARY KEY(product_id,attribute_id,value_key)
);
CREATE TABLE IF NOT EXISTS product_images (product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE, url TEXT NOT NULL, PRIMARY KEY(product_id,url));
CREATE TABLE IF NOT EXISTS product_offers (
 product_id TEXT PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE, price DOUBLE PRECISION NOT NULL,
 currency TEXT NOT NULL, original_price DOUBLE PRECISION, discount DOUBLE PRECISION, seller TEXT, product_url TEXT,
 availability TEXT, observed_at TEXT, price_kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS product_reviews (
 product_id TEXT PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE, rating DOUBLE PRECISION, review_count INTEGER,
 observed_at TEXT
);
CREATE TABLE IF NOT EXISTS product_sources (
 product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE, dataset_id TEXT NOT NULL REFERENCES datasets(id),
 original_id TEXT, original_file TEXT, source_category TEXT, PRIMARY KEY(product_id,dataset_id)
);
CREATE TABLE IF NOT EXISTS user_preferences (owner_id TEXT PRIMARY KEY, preferences TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat_sessions (id TEXT PRIMARY KEY, owner_id TEXT, preferences TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recommendation_history (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE, product_ids TEXT NOT NULL, criteria TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comparison_history (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE, product_ids TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS import_logs (id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, imported_at TEXT NOT NULL, row_count INTEGER NOT NULL, rejected_count INTEGER NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS classification_review_queue (product_id TEXT PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE, reason TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS master_schema_version (version TEXT PRIMARY KEY, migrated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS master_classification_cat_type ON product_classifications(category_id,product_type_key,brand_id);
CREATE INDEX IF NOT EXISTS master_classification_sub ON product_classifications(subcategory_id);
CREATE INDEX IF NOT EXISTS master_classification_brand ON product_classifications(brand_id);
CREATE INDEX IF NOT EXISTS master_attribute_lookup ON product_attribute_values(attribute_id,value_key,product_id);
CREATE INDEX IF NOT EXISTS master_attribute_number ON product_attribute_values(attribute_id,numeric_value,product_id);
CREATE INDEX IF NOT EXISTS master_price ON products(currency,price,id);
CREATE INDEX IF NOT EXISTS master_sources_dataset ON product_sources(dataset_id);
CREATE INDEX IF NOT EXISTS master_recommendation_session ON recommendation_history(session_id,created_at);
