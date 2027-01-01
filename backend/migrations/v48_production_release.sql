-- V4.8 additive release migration, run by owner only after backup and isolated rehearsal.
-- Catalog rows are unchanged; no DELETE permission on workspace_epochs or evidence.
BEGIN;
CREATE TABLE IF NOT EXISTS v3_schema_version (version TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS product_visual_embeddings (product_id TEXT REFERENCES products(id), model TEXT NOT NULL, embedding TEXT NOT NULL, source_url TEXT NOT NULL, PRIMARY KEY(product_id,model));
CREATE TABLE IF NOT EXISTS product_compatibility (product_id TEXT REFERENCES products(id), accessory_id TEXT REFERENCES products(id), status TEXT NOT NULL CHECK(status IN ('compatible','incompatible','unknown')), evidence TEXT NOT NULL, PRIMARY KEY(product_id,accessory_id));
CREATE TABLE IF NOT EXISTS product_size_charts (id TEXT PRIMARY KEY, brand_id TEXT REFERENCES brands(id), category_id TEXT REFERENCES categories(id), chart TEXT NOT NULL, source_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customer_review_texts (id TEXT PRIMARY KEY, product_id TEXT REFERENCES products(id), review_text TEXT NOT NULL, source_url TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS v3_review_product ON customer_review_texts(product_id);
CREATE TABLE IF NOT EXISTS product_bundles (id TEXT PRIMARY KEY, session_id TEXT REFERENCES chat_sessions(id), products TEXT NOT NULL, total DOUBLE PRECISION NOT NULL, currency TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence_images (id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id), source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, mime TEXT NOT NULL, image_base64 TEXT NOT NULL, descriptor TEXT NOT NULL, sha256 TEXT NOT NULL, imported_at TEXT NOT NULL, UNIQUE(product_id,sha256));
CREATE INDEX IF NOT EXISTS evidence_image_product ON evidence_images(product_id);
CREATE TABLE IF NOT EXISTS evidence_reviews (id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id), source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, review_text TEXT NOT NULL, imported_at TEXT NOT NULL, UNIQUE(product_id,review_text));
CREATE INDEX IF NOT EXISTS evidence_review_product ON evidence_reviews(product_id);
CREATE TABLE IF NOT EXISTS evidence_compatibility (product_id TEXT NOT NULL REFERENCES products(id), accessory_id TEXT NOT NULL REFERENCES products(id), status TEXT NOT NULL CHECK(status IN ('compatible','incompatible')), source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, evidence TEXT NOT NULL, imported_at TEXT NOT NULL, PRIMARY KEY(product_id,accessory_id), CHECK(product_id<>accessory_id));
CREATE TABLE IF NOT EXISTS evidence_size_charts (product_id TEXT PRIMARY KEY REFERENCES products(id), source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, chart TEXT NOT NULL, imported_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence_image_links (product_id TEXT NOT NULL REFERENCES products(id), image_url TEXT NOT NULL, source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, imported_at TEXT NOT NULL, PRIMARY KEY(product_id,image_url));
CREATE TABLE IF NOT EXISTS evidence_review_bundles (id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id), source_url TEXT NOT NULL, license TEXT NOT NULL, author TEXT NOT NULL, review_text TEXT NOT NULL, reported_ids INTEGER NOT NULL, imported_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS evidence_bundle_product ON evidence_review_bundles(product_id);
INSERT INTO v3_schema_version(version) VALUES ('1'),('2') ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS public.workspace_epochs (user_id TEXT PRIMARY KEY, epoch TEXT NOT NULL);
GRANT SELECT,INSERT,UPDATE ON TABLE workspace_epochs TO shopsmart_app;
GRANT SELECT ON TABLE v3_schema_version,product_visual_embeddings,product_compatibility,product_size_charts,customer_review_texts,evidence_images,evidence_reviews,evidence_compatibility,evidence_size_charts,evidence_image_links,evidence_review_bundles TO shopsmart_app;
GRANT SELECT,INSERT,DELETE ON TABLE product_bundles TO shopsmart_app;
GRANT DELETE ON TABLE chat_sessions,comparison_history,recommendation_history,user_preferences,workspaces TO shopsmart_app;
COMMIT;
SELECT COUNT(*) AS products, (SELECT COUNT(*) FROM v3_schema_version) AS v3_versions, (SELECT COUNT(*) FROM workspace_epochs) AS epoch_rows, has_table_privilege('shopsmart_app','workspace_epochs','SELECT,INSERT,UPDATE') AS epoch_role,has_table_privilege('shopsmart_app','workspace_epochs','DELETE') AS epoch_delete FROM products;
