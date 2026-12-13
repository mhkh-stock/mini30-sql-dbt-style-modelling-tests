-- Mini #30 raw ("source") schema — Sawan Traders SAMPLE data.
-- Raw tables mirror the CSVs exactly: messy text stays messy here.
-- Cleaning happens in models/staging/, never in the raw layer.
-- demo.db is rebuilt by src/build.py and is NOT uploaded to GitHub.

CREATE TABLE raw_customers (
    customer_code TEXT, customer_name TEXT, city TEXT, segment TEXT,
    signup_date TEXT, _loaded_at TEXT
);
CREATE TABLE raw_products (
    product_code TEXT, product_name TEXT, category TEXT,
    unit_price_pkr TEXT,          -- text on purpose: "68,500"
    unit_cost_pkr INTEGER, is_active INTEGER, _loaded_at TEXT
);
CREATE TABLE raw_orders (
    order_id TEXT, customer_code TEXT, order_date TEXT,  -- ISO or DD/MM/YYYY
    channel TEXT, status TEXT, discount_pct TEXT, _loaded_at TEXT
);
CREATE TABLE raw_order_items (
    order_id TEXT, line_no INTEGER, product_code TEXT, qty INTEGER,
    unit_price_pkr INTEGER, _loaded_at TEXT
);
-- Batch-2 incremental drop (Jan 2026 + corrections + duplicates)
CREATE TABLE raw_customers_batch2 (
    customer_code TEXT, customer_name TEXT, city TEXT, segment TEXT,
    signup_date TEXT, _loaded_at TEXT
);
CREATE TABLE raw_orders_batch2 (
    order_id TEXT, customer_code TEXT, order_date TEXT,
    channel TEXT, status TEXT, discount_pct TEXT, _loaded_at TEXT
);
CREATE TABLE raw_order_items_batch2 (
    order_id TEXT, line_no INTEGER, product_code TEXT, qty INTEGER,
    unit_price_pkr INTEGER, _loaded_at TEXT
);
