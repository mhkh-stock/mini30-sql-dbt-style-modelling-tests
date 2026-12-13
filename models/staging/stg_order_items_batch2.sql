-- stg_order_items_batch2: typed line grain, dedupe-latest.
-- Grain: one row per (order_id, line_no) — an exact duplicate
-- re-landed line must not double-count revenue.
CREATE VIEW stg_order_items_batch2 AS
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY order_id, line_no
               ORDER BY _loaded_at DESC, rowid DESC) AS rn
    FROM raw_order_items_batch2
)
SELECT order_id, CAST(line_no AS INTEGER) AS line_no, product_code,
       CAST(qty AS INTEGER) AS qty,
       CAST(unit_price_pkr AS INTEGER) AS unit_price_pkr, _loaded_at
FROM ranked
WHERE rn = 1;
