-- mart_monthly_sales: reporting aggregate over fct_orders.
-- Rebuilt (full refresh) after every incremental merge — small
-- aggregates are cheap; the big fact is what goes incremental.
CREATE TABLE mart_monthly_sales AS
SELECT SUBSTR(order_date, 1, 7) AS year_month,
       COUNT(*) AS orders,
       SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END)
           AS completed_orders,
       SUM(units) AS units,
       SUM(revenue_pkr) AS revenue_pkr,
       SUM(margin_pkr) AS margin_pkr
FROM fct_orders
GROUP BY year_month
ORDER BY year_month;
