-- Lesson 6: relationships generic test = anti-join for orphans.
-- Zero rows back = every fact key exists in its dimension.
SELECT f.order_id, f.customer_key
FROM fct_orders f
LEFT JOIN dim_customers d ON d.customer_key = f.customer_key
WHERE f.customer_key IS NOT NULL AND d.customer_key IS NULL;
