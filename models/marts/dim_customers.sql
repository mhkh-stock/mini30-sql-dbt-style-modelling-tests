-- dim_customers: SCD Type 1 (current values only, overwritten).
-- customer_key is a dbt_utils-style surrogate: md5 of the natural
-- key. SQLite has no md5(), so src/build.py registers one — in real
-- dbt this is {{ dbt_utils.generate_surrogate_key(['customer_code']) }}.
CREATE TABLE dim_customers AS
SELECT md5(customer_code) AS customer_key, customer_code,
       customer_name, city, segment, signup_date
FROM stg_customers;
