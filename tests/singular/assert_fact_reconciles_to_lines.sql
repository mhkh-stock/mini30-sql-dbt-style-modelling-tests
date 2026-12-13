-- severity: error
-- Singular test: fct_orders revenue must equal fct_order_lines
-- revenue, order by order (grain reconciliation).
SELECT o.order_id, o.revenue_pkr AS order_revenue,
       SUM(l.revenue_pkr) AS line_revenue
FROM fct_orders o
JOIN fct_order_lines l ON l.order_id = o.order_id
GROUP BY o.order_id, o.revenue_pkr
HAVING o.revenue_pkr <> SUM(l.revenue_pkr);
