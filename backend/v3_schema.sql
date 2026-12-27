CREATE TABLE IF NOT EXISTS v3_schema_version (version TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS product_visual_embeddings (product_id TEXT REFERENCES products(id), model TEXT NOT NULL, embedding TEXT NOT NULL, source_url TEXT NOT NULL, PRIMARY KEY(product_id,model));
CREATE TABLE IF NOT EXISTS product_compatibility (product_id TEXT REFERENCES products(id), accessory_id TEXT REFERENCES products(id), status TEXT NOT NULL CHECK(status IN ('compatible','incompatible','unknown')), evidence TEXT NOT NULL, PRIMARY KEY(product_id,accessory_id));
CREATE TABLE IF NOT EXISTS product_size_charts (id TEXT PRIMARY KEY, brand_id TEXT REFERENCES brands(id), category_id TEXT REFERENCES categories(id), chart TEXT NOT NULL, source_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customer_review_texts (id TEXT PRIMARY KEY, product_id TEXT REFERENCES products(id), review_text TEXT NOT NULL, source_url TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS v3_review_product ON customer_review_texts(product_id);
CREATE TABLE IF NOT EXISTS product_bundles (id TEXT PRIMARY KEY, session_id TEXT REFERENCES chat_sessions(id), products TEXT NOT NULL, total DOUBLE PRECISION NOT NULL, currency TEXT NOT NULL, created_at TEXT NOT NULL);
