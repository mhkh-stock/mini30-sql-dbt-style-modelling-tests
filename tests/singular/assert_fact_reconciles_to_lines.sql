-- severity: error
-- Singular test: fct_orders revenue must equal fct_order_lines
-- revenue, order by order (grain reconciliation). LEFT JOIN +
-- COALESCE so a zero-line order (or a NULL revenue) cannot slip
-- past the comparison the way an inner join / bare <> would.
SELECT o.order_id, o.revenue_pkr AS order_revenue,
       COALESCE(SUM(l.revenue_pkr), 0) AS line_revenue
FROM fct_orders o
LEFT JOIN fct_order_lines l ON l.order_id = o.order_id
GROUP BY o.order_id, o.revenue_pkr
HAVING COALESCE(o.revenue_pkr, -1)
       <> COALESCE(SUM(l.revenue_pkr), 0);
