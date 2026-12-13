-- Lesson 3: surrogate keys = md5(natural key), dbt_utils style.
-- Stable across reloads, join-friendly, no source-system leakage.
SELECT customer_key, customer_code, customer_name, city, segment
FROM dim_customers ORDER BY customer_code LIMIT 10;
