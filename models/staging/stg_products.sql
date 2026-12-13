-- stg_products: cast the comma-formatted price text to INTEGER,
-- canonicalise category, dedupe-latest.
-- Grain: one row per product_code — a duplicated catalogue row
-- must never multiply every order line that joins to it.
CREATE VIEW stg_products AS
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY product_code
               ORDER BY _loaded_at DESC, rowid DESC) AS rn
    FROM raw_products
)
SELECT
    product_code,
    TRIM(product_name) AS product_name,
    NULLIF(CASE LOWER(TRIM(category))
        WHEN 'electronics' THEN 'Electronics'
        WHEN 'furniture' THEN 'Furniture'
        WHEN 'kitchen' THEN 'Kitchen'
        WHEN 'stationery' THEN 'Stationery'
        ELSE TRIM(category) END, '') AS category,
    CAST(REPLACE(unit_price_pkr, ',', '') AS INTEGER) AS unit_price_pkr,
    CAST(unit_cost_pkr AS INTEGER) AS unit_cost_pkr,
    CAST(is_active AS INTEGER) AS is_active,
    _loaded_at
FROM ranked
WHERE rn = 1;
