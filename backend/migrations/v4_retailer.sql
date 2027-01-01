-- Isolated additive storage. Apply only after authorization and a backup.
CREATE TABLE IF NOT EXISTS retailer_offers_v4 (
 retailer TEXT NOT NULL, external_id TEXT NOT NULL, canonical_product_id TEXT REFERENCES products(id),
 title TEXT NOT NULL, category TEXT NOT NULL, brand TEXT, model TEXT, variant TEXT,
 price DOUBLE PRECISION, original_price DOUBLE PRECISION, currency TEXT NOT NULL, product_url TEXT NOT NULL,
 available BOOLEAN, specifications TEXT NOT NULL, observed_at TEXT NOT NULL, authorization_ref TEXT NOT NULL,
 PRIMARY KEY(retailer,external_id)
);
CREATE TABLE IF NOT EXISTS retailer_prices_v4 (
 retailer TEXT NOT NULL, external_id TEXT NOT NULL, observed_at TEXT NOT NULL,
 price DOUBLE PRECISION NOT NULL, currency TEXT NOT NULL,
 PRIMARY KEY(retailer,external_id,observed_at), FOREIGN KEY(retailer,external_id) REFERENCES retailer_offers_v4(retailer,external_id)
);
CREATE INDEX IF NOT EXISTS v4_offer_category_price ON retailer_offers_v4(category,currency,price);
CREATE INDEX IF NOT EXISTS v4_offer_canonical ON retailer_offers_v4(canonical_product_id);
