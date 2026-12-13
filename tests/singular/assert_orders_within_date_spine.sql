-- severity: warn
-- Singular test: every order date falls inside dim_date's spine.
SELECT order_id, order_date FROM fct_orders
WHERE order_date < '2025-01-01' OR order_date > '2026-01-31';
