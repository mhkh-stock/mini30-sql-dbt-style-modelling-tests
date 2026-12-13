-- stg_order_items: typed line grain. One row per (order_id, line_no).
CREATE VIEW stg_order_items AS
SELECT order_id, CAST(line_no AS INTEGER) AS line_no, product_code,
       CAST(qty AS INTEGER) AS qty,
       CAST(unit_price_pkr AS INTEGER) AS unit_price_pkr, _loaded_at
FROM raw_order_items;
