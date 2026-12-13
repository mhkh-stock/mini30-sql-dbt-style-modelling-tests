-- fct_orders: GRAIN = one row per order. revenue_pkr is recognised
-- only on Completed orders; net_amount_pkr keeps every status so
-- cancellations/returns stay auditable. Incremental target: the
-- batch-2 merge (models/marts/fct_orders__incremental_merge.sql)
-- upserts into this table by order_id.
CREATE TABLE fct_orders AS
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
FROM stg_orders o
JOIN int_order_lines l ON l.order_id = o.order_id
GROUP BY o.order_id, o.customer_code, o.order_date, o.channel,
         o.status, o.discount_pct
;
