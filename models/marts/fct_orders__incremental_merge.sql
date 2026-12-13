-- INCREMENTAL MERGE (dbt: materialized='incremental',
-- unique_key='order_id', incremental_strategy='delete+insert').
-- Plain-SQL equivalent: delete any fact rows whose order_id appears
-- in the batch, then insert the batch version. New orders insert,
-- corrected orders replace, exact duplicates replace themselves —
-- so re-running the same batch changes nothing (idempotent).
DELETE FROM fct_orders
WHERE order_id IN (SELECT order_id FROM stg_orders_batch2);
INSERT INTO fct_orders
SELECT
    o.order_id,
    md5(o.customer_code) AS customer_key,
    CAST(STRFTIME('%Y%m%d', o.order_date) AS INTEGER) AS date_key,
    o.order_date, o.channel, o.status, o.discount_pct,
    COUNT(*) AS line_count,
    SUM(l.qty) AS units,
    SUM(l.gross_amount_pkr) AS gross_amount_pkr,
    SUM(l.gross_amount_pkr) - SUM(l.net_amount_pkr)
        AS discount_amount_pkr,
    SUM(l.net_amount_pkr) AS net_amount_pkr,
    CASE WHEN o.status = 'Completed' THEN SUM(l.net_amount_pkr)
         ELSE 0 END AS revenue_pkr,
    CASE WHEN o.status = 'Completed' THEN SUM(l.cost_amount_pkr)
         ELSE 0 END AS cost_pkr,
    CASE WHEN o.status = 'Completed'
         THEN SUM(l.net_amount_pkr) - SUM(l.cost_amount_pkr)
         ELSE 0 END AS margin_pkr
FROM stg_orders_batch2 o
JOIN int_order_lines_batch2 l ON l.order_id = o.order_id
GROUP BY o.order_id, o.customer_code, o.order_date, o.channel,
         o.status, o.discount_pct
;
