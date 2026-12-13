-- int_order_lines_batch2: same money definition for the drop.
CREATE VIEW int_order_lines_batch2 AS
SELECT
    o.order_id, i.line_no, o.customer_code, o.order_date,
    o.channel, o.status, o.discount_pct, i.product_code, i.qty,
    i.unit_price_pkr,
    i.qty * i.unit_price_pkr AS gross_amount_pkr,
    CAST(ROUND(i.qty * i.unit_price_pkr * (1 - o.discount_pct))
         AS INTEGER) AS net_amount_pkr,
    i.qty * p.unit_cost_pkr AS cost_amount_pkr
FROM stg_orders_batch2 o
JOIN stg_order_items_batch2 i ON i.order_id = o.order_id
JOIN stg_products p ON p.product_code = i.product_code
;
