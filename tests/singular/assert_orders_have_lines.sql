-- severity: error
-- Singular test: every order in the fact has at least one line.
-- A no-item order is kept visible at zero money by the LEFT JOIN
-- in fct_orders; this test names it instead of letting it vanish.
SELECT order_id, order_date, status, line_count
FROM fct_orders
WHERE line_count = 0;
