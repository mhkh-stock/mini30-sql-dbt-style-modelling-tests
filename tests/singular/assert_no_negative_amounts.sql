-- severity: error
-- Singular test: no negative money or quantities anywhere in facts.
SELECT order_id, line_no, qty, net_amount_pkr
FROM fct_order_lines
WHERE qty <= 0 OR net_amount_pkr < 0 OR revenue_pkr < 0;
