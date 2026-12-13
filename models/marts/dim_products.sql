-- dim_products: one row per product, surrogate key + margin band.
CREATE TABLE dim_products AS
SELECT md5(product_code) AS product_key, product_code, product_name,
       category, unit_price_pkr, unit_cost_pkr,
       unit_price_pkr - unit_cost_pkr AS unit_margin_pkr, is_active
FROM stg_products;
