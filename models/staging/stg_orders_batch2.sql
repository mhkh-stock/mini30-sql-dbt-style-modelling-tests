-- stg_orders_batch2: ISO-normalise dates (DD/MM/YYYY -> YYYY-MM-DD),
-- canonicalise channel/status, cast discount, dedupe-latest.
-- Grain: one row per order_id — a re-landed duplicate order row
-- must never join the lines twice and double-count money.
-- Empty channel/status becomes NULL so not_null tests see it
-- (accepted_values alone passes NULL, exactly as in real dbt).
CREATE VIEW stg_orders_batch2 AS
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY order_id
               ORDER BY _loaded_at DESC, rowid DESC) AS rn
    FROM raw_orders_batch2
)
SELECT
    order_id,
    customer_code,
    CASE WHEN order_date LIKE '%/%/%'
         THEN SUBSTR(order_date, 7, 4) || '-' ||
              SUBSTR(order_date, 4, 2) || '-' ||
              SUBSTR(order_date, 1, 2)
         ELSE order_date END AS order_date,
    NULLIF(CASE LOWER(TRIM(channel))
        WHEN 'in-store' THEN 'In-Store' WHEN 'online' THEN 'Online'
        WHEN 'phone' THEN 'Phone' WHEN 'whatsapp' THEN 'WhatsApp'
        ELSE TRIM(channel) END, '') AS channel,
    NULLIF(CASE LOWER(TRIM(status))
        WHEN 'completed' THEN 'Completed'
        WHEN 'cancelled' THEN 'Cancelled'
        WHEN 'returned' THEN 'Returned'
        ELSE TRIM(status) END, '') AS status,
    CAST(discount_pct AS REAL) AS discount_pct,
    _loaded_at
FROM ranked
WHERE rn = 1;
