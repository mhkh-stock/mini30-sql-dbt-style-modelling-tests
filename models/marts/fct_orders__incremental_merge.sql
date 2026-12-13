-- INCREMENTAL MERGE (dbt: materialized='incremental',
-- unique_key='order_id', incremental_strategy='delete+insert').
-- Plain-SQL equivalent: delete any fact rows whose order_id appears
-- in the batch, then insert the batch version. New orders insert,
-- corrected orders replace, exact duplicates replace themselves —
-- so re-running the same batch changes nothing (idempotent).
-- The batch is authoritative: _loaded_at is not a watermark here,
-- so a correction replaces even if it lands out of order. There is
-- no delete signal: an order absent from the batch stays. A batch
-- order with no lines replaces at zero money and is named by
-- assert_orders_have_lines — it never silently deletes the order.
DELETE FROM fct_orders
WHERE order_id IN (SELECT order_id FROM stg_orders_batch2);
INSERT INTO fct_orders
SELECT
    o.order_id,
    md5(o.customer_code) AS customer_key,
    CAST(STRFTIME('%Y%m%d', o.order_date) AS INTEGER) AS date_key,
    o.order_date, o.channel, o.status, o.discount_pct,
    COUNT(l.order_id) AS line_count,
    COALESCE(SUM(l.qty), 0) AS units,
    COALESCE(SUM(l.gross_amount_pkr), 0) AS gross_amount_pkr,
    COALESCE(SUM(l.gross_amount_pkr), 0)
        - COALESCE(SUM(l.net_amount_pkr), 0)
        AS discount_amount_pkr,
    COALESCE(SUM(l.net_amount_pkr), 0) AS net_amount_pkr,
    CASE WHEN o.status = 'Completed'
         THEN COALESCE(SUM(l.net_amount_pkr), 0)
         ELSE 0 END AS revenue_pkr,
    CASE WHEN o.status = 'Completed'
         THEN COALESCE(SUM(l.cost_amount_pkr), 0)
         ELSE 0 END AS cost_pkr,
    CASE WHEN o.status = 'Completed'
         THEN COALESCE(SUM(l.net_amount_pkr), 0)
              - COALESCE(SUM(l.cost_amount_pkr), 0)
         ELSE 0 END AS margin_pkr
FROM stg_orders_batch2 o
LEFT JOIN int_order_lines_batch2 l ON l.order_id = o.order_id
GROUP BY o.order_id, o.customer_code, o.order_date, o.channel,
         o.status, o.discount_pct
;
