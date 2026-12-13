-- severity: error
-- Singular test: every landed order line belongs to a landed
-- order (batch 1 or batch 2). Orphan lines would otherwise be
-- dropped silently by the intermediate join.
SELECT i.order_id, i.line_no, i.product_code
FROM (SELECT order_id, line_no, product_code FROM stg_order_items
      UNION ALL
      SELECT order_id, line_no, product_code
      FROM stg_order_items_batch2) i
LEFT JOIN (SELECT order_id FROM stg_orders
           UNION SELECT order_id FROM stg_orders_batch2) o
  ON o.order_id = i.order_id
WHERE o.order_id IS NULL;
