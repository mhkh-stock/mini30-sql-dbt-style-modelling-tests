-- Lesson 5: declare the grain, then measures follow.
-- fct_orders grain = 1 row/order; revenue only on Completed.
SELECT status, COUNT(*) AS orders, SUM(units) AS units,
       SUM(net_amount_pkr) AS net_amount_pkr,
       SUM(revenue_pkr) AS revenue_pkr, SUM(margin_pkr) AS margin_pkr
FROM fct_orders GROUP BY status ORDER BY status;
