-- stg_products: cast the comma-formatted price text to INTEGER,
-- canonicalise category. Grain: one row per product_code.
CREATE VIEW stg_products AS
SELECT
    product_code,
    TRIM(product_name) AS product_name,
    CASE LOWER(TRIM(category))
        WHEN 'electronics' THEN 'Electronics'
        WHEN 'furniture' THEN 'Furniture'
        WHEN 'kitchen' THEN 'Kitchen'
        WHEN 'stationery' THEN 'Stationery'
        ELSE TRIM(category) END AS category,
    CAST(REPLACE(unit_price_pkr, ',', '') AS INTEGER) AS unit_price_pkr,
    CAST(unit_cost_pkr AS INTEGER) AS unit_cost_pkr,
    CAST(is_active AS INTEGER) AS is_active,
    _loaded_at
FROM raw_products;
