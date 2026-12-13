-- Line-grain twin of the fct_orders merge: delete+insert by order_id.
DELETE FROM fct_order_lines
WHERE order_id IN (SELECT order_id FROM stg_orders_batch2);
INSERT INTO fct_order_lines
SELECT
    l.order_id, l.line_no,
    md5(l.customer_code) AS customer_key,
    md5(l.product_code) AS product_key,
    CAST(STRFTIME('%Y%m%d', l.order_date) AS INTEGER) AS date_key,
    l.order_date, l.channel, l.status, l.qty, l.unit_price_pkr,
    l.gross_amount_pkr, l.net_amount_pkr,
    CASE WHEN l.status = 'Completed' THEN l.net_amount_pkr
         ELSE 0 END AS revenue_pkr,
    CASE WHEN l.status = 'Completed' THEN l.cost_amount_pkr
         ELSE 0 END AS cost_pkr
FROM int_order_lines_batch2 l
;
