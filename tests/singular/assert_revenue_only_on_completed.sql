-- severity: error
-- Singular test: recognised revenue must be 0 unless Completed.
-- NULL status counts as not Completed (a bare status <> 'Completed'
-- is NULL, not true, and would let the row pass).
SELECT order_id, status, revenue_pkr
FROM fct_orders
WHERE (status IS NULL OR status <> 'Completed')
  AND COALESCE(revenue_pkr, 0) <> 0;
