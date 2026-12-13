-- fct_order_lines: GRAIN = one row per (order_id, line_no).
CREATE TABLE fct_order_lines AS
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
FROM int_order_lines l
;
