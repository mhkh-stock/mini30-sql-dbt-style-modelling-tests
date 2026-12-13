-- severity: error
-- Singular test: store policy caps discount at 30%. The SAMPLE
-- data plants 4 orders at 45%, so this test FAILS with 4 rows —
-- reported honestly, never deleted to make the run green.
SELECT order_id, order_date, channel, discount_pct
FROM fct_orders
WHERE discount_pct > 0.30;
