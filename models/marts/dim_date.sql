-- dim_date: calendar spine 2025-01-01..2026-01-31 (recursive CTE,
-- the plain-SQL stand-in for dbt_utils.date_spine).
CREATE TABLE dim_date AS
WITH RECURSIVE spine(d) AS (
    SELECT DATE('2025-01-01')
    UNION ALL SELECT DATE(d, '+1 day') FROM spine
    WHERE d < DATE('2026-01-31')
)
SELECT CAST(STRFTIME('%Y%m%d', d) AS INTEGER) AS date_key,
       d AS date_day,
       CAST(STRFTIME('%Y', d) AS INTEGER) AS year,
       CAST(STRFTIME('%m', d) AS INTEGER) AS month,
       STRFTIME('%Y-%m', d) AS year_month,
       CASE CAST(STRFTIME('%w', d) AS INTEGER)
           WHEN 0 THEN 'Sunday' WHEN 1 THEN 'Monday'
           WHEN 2 THEN 'Tuesday' WHEN 3 THEN 'Wednesday'
           WHEN 4 THEN 'Thursday' WHEN 5 THEN 'Friday'
           ELSE 'Saturday' END AS day_name,
       CASE WHEN STRFTIME('%w', d) IN ('0', '6') THEN 1 ELSE 0 END
           AS is_weekend
FROM spine;
