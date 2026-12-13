-- SCD1 merge for new batch-2 customers: insert new keys, overwrite
-- existing rows with the latest attributes (no history kept).
DELETE FROM dim_customers
WHERE customer_code IN (SELECT customer_code
                        FROM stg_customers_batch2);
INSERT INTO dim_customers
SELECT md5(customer_code), customer_code, customer_name, city,
       segment, signup_date
FROM stg_customers_batch2;
