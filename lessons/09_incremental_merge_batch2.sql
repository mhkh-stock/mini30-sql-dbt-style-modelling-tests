-- Lesson 9: incremental merge outcome — what batch 2 changed.
-- (Counts recorded by build.py around the delete+insert merge;
-- this query shows the January 2026 slice the merge inserted.)
SELECT SUBSTR(order_date, 1, 7) AS year_month, COUNT(*) AS orders,
       SUM(revenue_pkr) AS revenue_pkr
FROM fct_orders
WHERE order_date >= '2026-01-01'
GROUP BY year_month;
