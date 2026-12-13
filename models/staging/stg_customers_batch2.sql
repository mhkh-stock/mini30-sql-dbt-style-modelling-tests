-- stg_customers_batch2: same cleaning + dedupe-latest rules as
-- stg_customers, applied to the batch-2 drop before the SCD1 merge
-- (a duplicated customer in the drop must not duplicate the dim).
CREATE VIEW stg_customers_batch2 AS
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY customer_code
               ORDER BY _loaded_at DESC, rowid DESC) AS rn
    FROM raw_customers_batch2
)
SELECT
    customer_code,
    TRIM(customer_name) AS customer_name,
    NULLIF(CASE LOWER(TRIM(city))
        WHEN 'lahore' THEN 'Lahore' WHEN 'karachi' THEN 'Karachi'
        WHEN 'islamabad' THEN 'Islamabad'
        WHEN 'rawalpindi' THEN 'Rawalpindi'
        WHEN 'faisalabad' THEN 'Faisalabad' WHEN 'multan' THEN 'Multan'
        WHEN 'peshawar' THEN 'Peshawar' WHEN 'quetta' THEN 'Quetta'
        WHEN 'sialkot' THEN 'Sialkot'
        WHEN 'gujranwala' THEN 'Gujranwala'
        ELSE TRIM(city) END, '') AS city,
    NULLIF(CASE LOWER(TRIM(segment))
        WHEN 'retail' THEN 'Retail' WHEN 'wholesale' THEN 'Wholesale'
        ELSE TRIM(segment) END, '') AS segment,
    DATE(signup_date) AS signup_date,
    _loaded_at
FROM ranked
WHERE rn = 1;
