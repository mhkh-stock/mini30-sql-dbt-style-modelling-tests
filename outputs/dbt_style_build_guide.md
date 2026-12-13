# Mini #30 build guide — dbt-style modelling in plain SQL

SAMPLE data only (fictional Sawan Traders). dbt concepts are
implemented in plain SQL on SQLite; real dbt is NOT run.

## Run it (about 2 minutes)

```bash
pip install -r requirements.txt
python3 src/generate_data.py   # deterministic SAMPLE CSVs
python3 src/build.py           # models, merge, tests, outputs
python3 src/run_tests.py       # tests only (exit 1 = a FAIL)
python3 src/checks.py          # independent verification
```

## The layers

| Layer | Models | Rule |
|---|---|---|
| sources | raw_* (+ raw_*_batch2) | CSVs as they arrive, mess included |
| staging | stg_* views | rename, cast, canonicalise, dedupe — no business logic |
| intermediate | int_order_lines | the one place line money is defined |
| marts | dim_* / fct_* / mart_monthly_sales | declared grain, surrogate keys, recognised revenue |
| tests | schema.yml generics + tests/singular/ | zero rows back = pass |

## What batch 2 proved

- 95 new Jan-2026 orders inserted, 8 new customers inserted;
- 3 corrected December orders replaced in place;
- 5 exact duplicate re-sends absorbed with no double-count;
- revenue moved by PKR 3,601,968;
- re-running the identical merge changed nothing (idempotent), and a full-refresh rebuild reconciles to the incremental result rupee-for-rupee.

## Test outcome (honest)

38 pass / 1 warn / 1 fail of 40. The warn is the unapproved WhatsApp channel (accepted_values, severity=warn). The fail is real: 4 SAMPLE orders carry a 45% discount against a 30% policy cap (assert_discount_within_policy). Both are planted teaching cases, reported — never deleted to make the run green.

## Monthly recognised revenue (PKR)

| Month | Orders | Completed | Revenue | Margin |
|---|---|---|---|---|
| 2025-01 | 72 | 65 | 2,431,807 | 447,137 |
| 2025-02 | 68 | 63 | 2,805,391 | 524,001 |
| 2025-03 | 76 | 68 | 3,123,305 | 563,385 |
| 2025-04 | 80 | 74 | 2,269,214 | 397,664 |
| 2025-05 | 84 | 74 | 3,230,551 | 551,121 |
| 2025-06 | 79 | 74 | 2,976,557 | 601,397 |
| 2025-07 | 82 | 77 | 3,369,768 | 572,988 |
| 2025-08 | 86 | 83 | 2,986,385 | 605,485 |
| 2025-09 | 90 | 84 | 3,105,929 | 555,489 |
| 2025-10 | 94 | 83 | 3,937,272 | 665,292 |
| 2025-11 | 98 | 90 | 3,167,148 | 548,588 |
| 2025-12 | 108 | 97 | 4,156,095 | 782,275 |
| 2026-01 | 95 | 89 | 3,601,059 | 688,919 |

## Mapping to real dbt

| Here (plain SQL) | Real dbt |
|---|---|
| models/schema.yml + run_tests.py | schema.yml generic tests |
| tests/singular/*.sql | tests/ singular tests |
| models/sources.yml | sources.yml + freshness |
| delete+insert merge SQL | materialized='incremental', unique_key |
| md5() registered in Python | dbt_utils.generate_surrogate_key |
| recursive CTE spine | dbt_utils.date_spine |
| models/LINEAGE.md + dag_diagram.png | dbt docs / DAG |
