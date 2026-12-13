-- stg_orders: ISO-normalise dates (DD/MM/YYYY -> YYYY-MM-DD),
-- canonicalise channel/status, cast discount. One row per order_id.
CREATE VIEW stg_orders AS
SELECT
    order_id,
    customer_code,
    CASE WHEN order_date LIKE '%/%/%'
         THEN SUBSTR(order_date, 7, 4) || '-' ||
              SUBSTR(order_date, 4, 2) || '-' ||
              SUBSTR(order_date, 1, 2)
         ELSE order_date END AS order_date,
    CASE LOWER(TRIM(channel))
        WHEN 'in-store' THEN 'In-Store' WHEN 'online' THEN 'Online'
        WHEN 'phone' THEN 'Phone' WHEN 'whatsapp' THEN 'WhatsApp'
        ELSE TRIM(channel) END AS channel,
    CASE LOWER(TRIM(status))
        WHEN 'completed' THEN 'Completed'
        WHEN 'cancelled' THEN 'Cancelled'
        WHEN 'returned' THEN 'Returned'
        ELSE TRIM(status) END AS status,
    CAST(discount_pct AS REAL) AS discount_pct,
    _loaded_at
FROM raw_orders;
