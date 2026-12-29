-- Additive only, no changes to historical catalog or user data.
CREATE TABLE IF NOT EXISTS retailer_reviews_v45 (
 retailer TEXT NOT NULL, external_id TEXT NOT NULL, external_review_id TEXT NOT NULL,
 canonical_product_id TEXT NOT NULL REFERENCES products(id),
 review_text TEXT NOT NULL, source_url TEXT NOT NULL, authorization_ref TEXT NOT NULL,
 rating DOUBLE PRECISION, reviewed_at TEXT, verified_purchase BOOLEAN, imported_at TEXT NOT NULL,
 PRIMARY KEY(retailer,external_id,external_review_id),
 FOREIGN KEY(retailer,external_id) REFERENCES retailer_offers_v4(retailer,external_id)
);
CREATE INDEX IF NOT EXISTS retailer_reviews_v45_product ON retailer_reviews_v45(canonical_product_id);
CREATE TABLE IF NOT EXISTS review_rank_summary_v45 (
 product_id TEXT PRIMARY KEY REFERENCES products(id),
 analyzed_count INTEGER NOT NULL, suspicious_count INTEGER NOT NULL,
 method TEXT NOT NULL, summary_json TEXT NOT NULL, updated_at TEXT NOT NULL
);
