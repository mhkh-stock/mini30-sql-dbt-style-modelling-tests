-- Lesson 4: SCD Type 1 — latest attributes overwrite, no history.
-- 3 customers changed city in the raw feed; the dim shows only now.
SELECT customer_code, customer_name, city
FROM dim_customers
WHERE customer_code IN ('CUST-021', 'CUST-022', 'CUST-023')
ORDER BY customer_code;
