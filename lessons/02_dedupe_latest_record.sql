-- Lesson 2: dedupe-latest with ROW_NUMBER over _loaded_at.
-- Raw customers carry 6 duplicate rows; staging keeps 1 per code.
SELECT (SELECT COUNT(*) FROM raw_customers) AS raw_customer_rows,
       (SELECT COUNT(*) FROM stg_customers) AS staged_customers,
       (SELECT COUNT(*) FROM raw_customers)
         - (SELECT COUNT(*) FROM stg_customers) AS duplicates_removed;
