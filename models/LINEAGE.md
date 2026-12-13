# Lineage / DAG — Mini #30

```
raw_customers ──────> stg_customers ──────┬─> dim_customers ──┐
raw_products ───────> stg_products ───────┼─> dim_products ───┤
raw_orders ─────────> stg_orders ────┐    │                   │
raw_order_items ────> stg_order_items┴─> int_order_lines ────┼─> fct_orders ───────┐
                                          │                   └─> fct_order_lines   │
raw_*_batch2 ───────> stg_*_batch2 ──> int_order_lines_batch2 ──(incremental merge)─┘
stg_customers_batch2 ───────────────────(SCD1 merge)──> dim_customers
(spine CTE) ──────────────────────────> dim_date ───────> fct_orders.date_key
fct_orders ───────────────────────────> mart_monthly_sales
schema.yml + tests/singular/ ─────────> 40 tests over staging + marts
```

Rules the DAG enforces: staging never joins business tables;
`int_order_lines` is the only place line money is defined; marts
never read raw; the batch-2 merge touches only the facts and the
customer dim; `mart_monthly_sales` is a cheap full-refresh aggregate
rebuilt after each merge. See `outputs/dag_diagram.png`.
