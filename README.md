# Mini #30 — SQL dbt-Style Modelling & Tests Pack

**Status:** built and verified locally; ready to publish.

**SAMPLE / DEMO data only.** Sawan Traders is a fictional store
invented for this pack. Never claimed as real client work.

**Honest scope, up front:** this pack implements dbt's *concepts* —
staging/marts layering, `schema.yml` generic tests, singular tests,
sources, incremental merge, surrogate keys, lineage — in **plain SQL
on SQLite. Real dbt is NOT run anywhere in this pack.** That is the
point: every idea dbt automates is shown as the SQL it compiles to,
so the concepts transfer to a real dbt project unchanged (the build
guide maps each piece to its dbt equivalent).

**Why this pack:** earlier minis taught querying (CTEs, joins,
window-style analysis) and a star schema — but not how a modern
analytics project is *organised and tested*: what belongs in staging
vs marts, how `unique`/`not_null`/`relationships`/`accepted_values`
tests actually work, or how an incremental load absorbs corrections
and duplicates without double-counting. This pack is that layer,
taught as 10 numbered lessons on 13 months of SAMPLE data
(Jan 2025 batch 1 + a Jan 2026 batch-2 drop).

## Business question

"How do I structure SQL models so they stay correct as new data
lands every month — and prove it with tests instead of hope?"

## Headline numbers (verified, SAMPLE data)

| Measure | Value |
|---|---|
| Raw batch 1 | 246 customer rows, 24 products, 1,017 orders, 2,021 lines |
| After staging dedupe | 240 customers (6 duplicates removed) |
| Batch 2 drop | 103 order rows = 95 new + 3 corrected + 5 duplicate re-sends; 8 new customers |
| Final facts | 1,112 orders, 2,202 lines, 248 customers, 396-day date spine |
| Recognised revenue (Completed only) | PKR 41,164,249 |
| Margin | PKR 7,507,509 |
| Batch-2 revenue delta | +PKR 3,605,736 (Jan 2026 PKR 3,601,059 + PKR 4,677 of corrections) |
| Tests | 70 total: **68 pass / 1 warn / 1 fail** |
| Idempotency | re-running the batch-2 merge: row counts and revenue unchanged |
| Reconciliation | full-refresh rebuild == incremental result, rupee-for-rupee |

The warn and the fail are planted teaching cases, reported — never
deleted to make the run green:

- **WARN** `accepted_values_fct_orders_channel` (11 rows): WhatsApp
  is real traffic but not yet an approved channel value, so the test
  is declared `severity: warn` in `models/schema.yml`.
- **FAIL** `assert_discount_within_policy` (4 rows): 4 SAMPLE orders
  carry a 45% discount against the 30% policy cap. A singular test
  catching real bad data is the system working.

## The 10 lessons

| # | Lesson | SQL | Output |
|---|---|---|---|
| 1 | Staging: rename, cast, canonicalise | `lessons/01_staging_rename_cast.sql` | 11 rows |
| 2 | Dedupe-latest with ROW_NUMBER | `lessons/02_dedupe_latest_record.sql` | 246 -> 240 |
| 3 | Surrogate keys (md5 of natural key) | `lessons/03_surrogate_keys.sql` | 10 rows |
| 4 | SCD Type 1 dimension | `lessons/04_scd1_dimension.sql` | 3 city changes |
| 5 | Fact grain & measures | `lessons/05_fact_grain_and_measures.sql` | 3 statuses |
| 6 | Relationships test (anti-join) | `lessons/06_relationships_test.sql` | 0 orphans |
| 7 | Unique + not_null tests | `lessons/07_unique_not_null_tests.sql` | 0 + 0 failing |
| 8 | Accepted values, severity=warn | `lessons/08_accepted_values_warn.sql` | WhatsApp 11 orders |
| 9 | Incremental merge (batch 2) | `lessons/09_incremental_merge_batch2.sql` | Jan 2026 slice |
| 10 | Idempotency & reconciliation | `lessons/10_idempotency_and_reconciliation.sql` | 1,112 / PKR 41,164,249 x3 |

## What is inside

| Path | What |
|---|---|
| `models/staging/stg_*.sql` | 7 staging views (batch 1 + batch 2): rename/cast/canonicalise/dedupe |
| `models/intermediate/int_order_lines*.sql` | The one place line money is defined |
| `models/marts/dim_*.sql`, `fct_*.sql`, `mart_monthly_sales.sql` | Marts with declared grain |
| `models/marts/*__incremental_merge.sql`, `dim_customers__scd1_merge.sql` | Delete+insert merge SQL |
| `models/schema.yml` | dbt-style model/test declarations (63 generic tests) |
| `models/sources.yml` | dbt-style source declarations + freshness |
| `models/LINEAGE.md` | DAG description |
| `macros/generic_tests.sql` | The 4 generic-test SQL templates |
| `tests/singular/*.sql` | 7 singular tests (1 planted fail) |
| `lessons/01..10_*.sql` | The 10 numbered lessons |
| `src/generate_data.py` | Deterministic SAMPLE generator (seed 31) |
| `src/build.py` | Full pipeline: load -> models -> merge x2 -> tests -> outputs |
| `src/run_tests.py` | schema.yml test runner (pass/warn/fail, dbt semantics) |
| `src/checks.py` | Independent verification from the raw CSVs |
| `outputs/summary.json` | Every headline number, machine-readable |
| `outputs/test_results.csv` / `.json` | All 70 test outcomes |
| `outputs/lesson_*.csv` | One result file per lesson |
| `outputs/monthly_sales.csv`, `model_row_counts.csv` | Mart + model sizes |
| `outputs/dag_diagram.png` | Lineage diagram |
| `outputs/chart_test_results.png` | 68 pass / 1 warn / 1 fail |
| `outputs/chart_revenue_trend.png` | Monthly revenue, batch-2 month highlighted |
| `outputs/dbt_style_build_guide.md` / `.pdf` | Step-by-step build + dbt mapping |
| `data/raw/*_SAMPLE.csv`, `data/raw/batch2/*` | SAMPLE inputs (see `data/README.md`) |

## How to run

```bash
pip install -r requirements.txt
python3 src/generate_data.py   # deterministic SAMPLE CSVs
python3 src/build.py           # models, merge, tests, outputs
python3 src/run_tests.py       # tests only (exit 1: the planted FAIL)
python3 src/checks.py          # independent verification, all pass
```

`data/demo.db` is rebuilt locally and gitignored (not uploaded).

## Definitions

- **Revenue recognised** only on `Completed` orders;
  `net_amount_pkr` keeps every status for audit.
- **Line net** = `ROUND(qty x unit_price x (1 - discount_pct))`
  whole rupees, defined once in `int_order_lines`.
- **Grains:** `fct_orders` 1 row/order; `fct_order_lines`
  1 row/(order, line); dims 1 row per natural key.
- **Surrogate keys** are md5 of the natural key (SQLite has no
  md5(), so `src/build.py` registers one — in real dbt this is
  `dbt_utils.generate_surrogate_key`).
- **Incremental merge** is delete+insert by `order_id`
  (dbt: `materialized='incremental'`, `unique_key='order_id'`).
  The batch is authoritative (no watermark), so a correction
  replaces even if it lands out of order; there is no delete
  signal — an order absent from the batch stays.
- **Staging dedupes every model** to the latest landed row per
  key, so a re-landed duplicate order/line/product/customer can
  never double-count. An order with no items stays in the fact
  at zero money and is named by `assert_orders_have_lines`;
  a line naming an unknown product keeps its revenue and is
  named by the relationships test.
- **The loader validates shape and types first** (exact columns
  in any order, integer/discount/date/timestamp checks) and
  builds to a temp DB, swapping in only on success — a missing
  or malformed drop is a clean FAIL that leaves the previous
  good build untouched. Semantic bad data (45% discount,
  WhatsApp channel) still loads and is caught by tests.

## Honest limits

- Real dbt is not run: no Jinja, no `ref()` graph resolution, no
  dbt docs site. `run_tests.py` re-implements generic-test
  compilation in ~160 lines to show the mechanism.
- `accepted_values` and `relationships` pass on NULL, exactly as
  in real dbt — which is why `schema.yml` pairs them with
  `not_null` wherever the value must exist.
- SCD is Type 1 only (no history); a Type 2 snapshot is the natural
  next step and is not claimed here.
- Freshness in `sources.yml` is declared, not enforced by a
  scheduler; there is no warehouse, CI, or orchestration.
- All data is SAMPLE; the 45%-discount fail and WhatsApp warn are
  planted so the test outcomes are honest, not all-green theatre.
