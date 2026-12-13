-- Lesson 7: unique + not_null generic tests on the fact grain.
SELECT 'unique: fct_orders.order_id' AS test_name,
       COUNT(*) AS failing_rows
FROM (SELECT order_id FROM fct_orders
      GROUP BY order_id HAVING COUNT(*) > 1)
UNION ALL
SELECT 'not_null: fct_orders.revenue_pkr', COUNT(*)
FROM fct_orders WHERE revenue_pkr IS NULL;
