-- stg_order_items_batch2: identical typing for the incremental drop.
CREATE VIEW stg_order_items_batch2 AS
SELECT order_id, CAST(line_no AS INTEGER) AS line_no, product_code,
       CAST(qty AS INTEGER) AS qty,
       CAST(unit_price_pkr AS INTEGER) AS unit_price_pkr, _loaded_at
FROM raw_order_items_batch2;
