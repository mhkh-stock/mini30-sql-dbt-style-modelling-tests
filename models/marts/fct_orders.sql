-- fct_orders: GRAIN = one row per order. revenue_pkr is recognised
-- only on Completed orders; net_amount_pkr keeps every status so
-- cancellations/returns stay auditable. Incremental target: the
-- batch-2 merge (models/marts/fct_orders__incremental_merge.sql)
-- upserts into this table by order_id.
-- LEFT JOIN lines: an order with no items stays in the fact at
-- zero money (assert_orders_have_lines names it) instead of
-- silently vanishing through an inner join.
CREATE TABLE fct_orders AS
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
FROM stg_orders o
LEFT JOIN int_order_lines l ON l.order_id = o.order_id
GROUP BY o.order_id, o.customer_code, o.order_date, o.channel,
         o.status, o.discount_pct
;
