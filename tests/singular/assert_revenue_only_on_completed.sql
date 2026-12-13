-- severity: error
-- Singular test: recognised revenue must be 0 unless Completed.
SELECT order_id, status, revenue_pkr
FROM fct_orders
WHERE status <> 'Completed' AND revenue_pkr <> 0;
