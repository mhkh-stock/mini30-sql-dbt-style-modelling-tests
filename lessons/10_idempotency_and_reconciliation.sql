-- Lesson 10: idempotency + reconciliation proof.
-- Re-running the batch-2 merge must leave these numbers untouched,
-- and the monthly mart must reconcile to the fact.
SELECT (SELECT COUNT(*) FROM fct_orders) AS fct_orders_rows,
       (SELECT SUM(revenue_pkr) FROM fct_orders) AS fct_revenue_pkr,
       (SELECT SUM(revenue_pkr) FROM mart_monthly_sales)
           AS mart_revenue_pkr,
       (SELECT SUM(revenue_pkr) FROM fct_order_lines)
           AS line_revenue_pkr;
