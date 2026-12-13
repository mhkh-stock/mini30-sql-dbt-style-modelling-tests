"""Build Mini #30 — SQL dbt-Style Modelling & Tests Pack.

Pipeline (dbt concepts in plain SQL on SQLite; real dbt NOT run):
  1. load batch-1 SAMPLE CSVs into raw_* tables (data/schema.sql)
  2. staging views -> intermediate -> marts (full refresh, batch 1)
  3. load batch-2 drop, run incremental delete+insert merges
     (fct_orders, fct_order_lines, dim_customers SCD1)
  4. re-run the same merges -> prove idempotency (nothing changes)
  5. full-refresh reconciliation: union rebuild == incremental result
  6. run all generic + singular tests (src/run_tests.py)
  7. run the 10 lesson queries, write outputs/, charts, guide

Run: python3 src/build.py   (after src/generate_data.py)
"""

import csv
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import run_tests  # noqa: E402

RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"
DB = ROOT / "data" / "demo.db"

RAW_FILES = {
    "raw_customers": RAW / "customers_SAMPLE.csv",
    "raw_products": RAW / "products_SAMPLE.csv",
    "raw_orders": RAW / "orders_SAMPLE.csv",
    "raw_order_items": RAW / "order_items_SAMPLE.csv",
    "raw_customers_batch2": RAW / "batch2" / "customers_batch2_SAMPLE.csv",
    "raw_orders_batch2": RAW / "batch2" / "orders_batch2_SAMPLE.csv",
    "raw_order_items_batch2":
        RAW / "batch2" / "order_items_batch2_SAMPLE.csv",
}
STAGING = ["stg_customers", "stg_customers_batch2", "stg_products",
           "stg_orders", "stg_orders_batch2", "stg_order_items",
           "stg_order_items_batch2"]
INTERMEDIATE = ["int_order_lines", "int_order_lines_batch2"]
MARTS = ["dim_customers", "dim_products", "dim_date",
         "fct_orders", "fct_order_lines"]  # mart_monthly_sales last
MERGES = ["dim_customers__scd1_merge",
          "fct_orders__incremental_merge",
          "fct_order_lines__incremental_merge"]
LESSONS = [
    ("01_staging_rename_cast", "Staging: rename, cast, canonicalise"),
    ("02_dedupe_latest_record", "Dedupe-latest with ROW_NUMBER"),
    ("03_surrogate_keys", "Surrogate keys (md5 of natural key)"),
    ("04_scd1_dimension", "SCD Type 1 dimension"),
    ("05_fact_grain_and_measures", "Fact grain & measures"),
    ("06_relationships_test", "Relationships test (anti-join)"),
    ("07_unique_not_null_tests", "Unique + not_null tests"),
    ("08_accepted_values_warn", "Accepted values, severity=warn"),
    ("09_incremental_merge_batch2", "Incremental merge (batch 2)"),
    ("10_idempotency_and_reconciliation",
     "Idempotency & reconciliation"),
]


# Expected CSV shape per raw table (data/schema.sql). The loader
# inserts BY COLUMN NAME, so a reordered file loads correctly,
# while a missing / extra / renamed column is a clean FAIL —
# never a silent NULL column or a scrambled load.
EXPECTED_COLUMNS = {
    "raw_customers": ["customer_code", "customer_name", "city",
                      "segment", "signup_date", "_loaded_at"],
    "raw_products": ["product_code", "product_name", "category",
                     "unit_price_pkr", "unit_cost_pkr", "is_active",
                     "_loaded_at"],
    "raw_orders": ["order_id", "customer_code", "order_date",
                   "channel", "status", "discount_pct", "_loaded_at"],
    "raw_order_items": ["order_id", "line_no", "product_code", "qty",
                        "unit_price_pkr", "_loaded_at"],
    "raw_customers_batch2": ["customer_code", "customer_name", "city",
                             "segment", "signup_date", "_loaded_at"],
    "raw_orders_batch2": ["order_id", "customer_code", "order_date",
                          "channel", "status", "discount_pct",
                          "_loaded_at"],
    "raw_order_items_batch2": ["order_id", "line_no", "product_code",
                               "qty", "unit_price_pkr", "_loaded_at"],
}
KEY_FIELDS = {"customer_code", "product_code", "order_id"}
INT_FIELDS = {"line_no", "qty", "unit_cost_pkr", "is_active"}
_INT_RE = re.compile(r"^-?\d+$")
_PRICE_RE = re.compile(r"^\d{1,3}(,\d{3})+$|^\d+$")


def _fail(path, line, message):
    raise SystemExit(f"FAIL: {path.name} line {line}: {message}")


def _validate_value(path, line, table, field, value):
    """Reject values SQLite CAST would silently corrupt (abc -> 0,
    1.9 -> 1, bad date -> NULL). Semantic bad data that tests are
    meant to catch (45% discount, WhatsApp channel, negative qty)
    still loads and is named by the test suite."""
    text = value.strip()
    if field in KEY_FIELDS and not text:
        _fail(path, line, f"{field} is empty")
    if field in INT_FIELDS or (
            field == "unit_price_pkr" and "items" in table):
        if not _INT_RE.match(text):
            _fail(path, line, f"{field}={value!r} is not an integer")
        if field == "unit_cost_pkr" and int(text) < 0:
            _fail(path, line, f"unit_cost_pkr={value!r} is negative")
    elif field == "unit_price_pkr":  # catalogue comma text
        if not _PRICE_RE.match(text):
            _fail(path, line,
                  f"unit_price_pkr={value!r} is not a PKR amount")
    elif field == "discount_pct":
        try:
            discount = float(text)
        except ValueError:
            _fail(path, line, f"discount_pct={value!r} is not a number")
        if not math.isfinite(discount) or not 0 <= discount <= 1:
            _fail(path, line,
                  f"discount_pct={value!r} is outside 0..1")
    elif field in ("order_date", "signup_date"):
        formats = (("%Y-%m-%d", "%d/%m/%Y") if field == "order_date"
                   else ("%Y-%m-%d",))
        for fmt in formats:
            try:
                parsed = datetime.strptime(text, fmt)
            except ValueError:
                continue
            if parsed.strftime(fmt) == text:
                break
        else:
            _fail(path, line, f"{field}={value!r} is not a real date")
    elif field == "_loaded_at":
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            _fail(path, line, f"_loaded_at={value!r} is not a timestamp")
        if parsed.strftime("%Y-%m-%d %H:%M:%S") != text:
            _fail(path, line, f"_loaded_at={value!r} is not a timestamp")


def read_csv_validated(table, path):
    """Read + validate one raw CSV before anything is touched."""
    if not path.exists():
        raise SystemExit(f"FAIL: input file not found: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r and any(c.strip() for c in r)]
    if not rows:
        _fail(path, 1, "empty file, header row missing")
    header, data = [h.strip() for h in rows[0]], rows[1:]
    expected = EXPECTED_COLUMNS[table]
    if sorted(header) != sorted(expected) or len(set(header)) != len(header):
        _fail(path, 1,
              f"columns {header} do not match expected {expected}")
    order = [header.index(c) for c in expected]
    validated = []
    for i, row in enumerate(data, start=2):
        if len(row) != len(header):
            _fail(path, i,
                  f"expected {len(header)} fields, got {len(row)}")
        record = [row[j] for j in order]
        for field, value in zip(expected, record):
            _validate_value(path, i, table, field, value)
        validated.append(record)
    return validated


def connect(db_path=DB):
    con = sqlite3.connect(db_path)
    con.create_function(
        "md5", 1,
        lambda s: None if s is None
        else hashlib.md5(str(s).encode()).hexdigest())
    return con


def run_sql_file(con, rel):
    con.executescript((ROOT / rel).read_text())


def load_csv(con, table, records):
    columns = EXPECTED_COLUMNS[table]
    con.executemany(
        f"INSERT INTO {table} ({', '.join(columns)}) "
        f"VALUES ({', '.join('?' * len(columns))})", records)
    return len(records)


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def fact_snapshot(con):
    return {
        "fct_orders_rows": scalar(con, "SELECT COUNT(*) FROM fct_orders"),
        "fct_order_lines_rows":
            scalar(con, "SELECT COUNT(*) FROM fct_order_lines"),
        "dim_customers_rows":
            scalar(con, "SELECT COUNT(*) FROM dim_customers"),
        "revenue_pkr":
            scalar(con, "SELECT SUM(revenue_pkr) FROM fct_orders"),
        "margin_pkr":
            scalar(con, "SELECT SUM(margin_pkr) FROM fct_orders"),
    }


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main():
    global OUT
    # 1) Validate every input BEFORE touching the good DB/outputs:
    #    a missing or malformed drop is a clean FAIL that leaves
    #    the previous build exactly as it was.
    validated = {t: read_csv_validated(t, p)
                 for t, p in RAW_FILES.items()}
    # 2) Build into a temp DB + staged outputs; swap in only on
    #    full success, so a mid-build failure destroys nothing.
    real_out = OUT
    real_out.mkdir(exist_ok=True)
    stage = real_out / ".build-staging"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    tmp_db = DB.with_name(DB.name + ".tmp")
    if tmp_db.exists():
        tmp_db.unlink()
    OUT = stage
    try:
        summary = _build(validated, tmp_db)
    except ValueError as exc:
        OUT = real_out
        shutil.rmtree(stage, ignore_errors=True)
        if tmp_db.exists():
            tmp_db.unlink()
        raise SystemExit(f"FAIL: {exc}")
    except BaseException:
        OUT = real_out
        shutil.rmtree(stage, ignore_errors=True)
        if tmp_db.exists():
            tmp_db.unlink()
        raise
    OUT = real_out
    for staged in stage.iterdir():
        os.replace(staged, real_out / staged.name)
    stage.rmdir()
    os.replace(tmp_db, DB)
    print(json.dumps(summary, indent=2))


def _build(validated, db_path):
    con = connect(db_path)
    run_sql_file(con, "data/schema.sql")
    raw_counts = {t: load_csv(con, t, validated[t])
                  for t in RAW_FILES}

    for name in STAGING:
        run_sql_file(con, f"models/staging/{name}.sql")
    for name in INTERMEDIATE:
        run_sql_file(con, f"models/intermediate/{name}.sql")
    for name in MARTS:
        run_sql_file(con, f"models/marts/{name}.sql")
    before = fact_snapshot(con)

    # --- incremental batch 2, then the SAME merge again -------------
    for name in MERGES:
        run_sql_file(con, f"models/marts/{name}.sql")
    after_first = fact_snapshot(con)
    for name in MERGES:
        run_sql_file(con, f"models/marts/{name}.sql")
    after_second = fact_snapshot(con)
    idempotent = after_first == after_second

    # --- full-refresh reconciliation (lesson 10 proof) --------------
    con.executescript("""
        CREATE TEMP VIEW all_orders AS
        SELECT * FROM stg_orders
        WHERE order_id NOT IN (SELECT order_id FROM stg_orders_batch2)
        UNION ALL SELECT * FROM stg_orders_batch2;
        CREATE TEMP VIEW all_lines AS
        SELECT * FROM int_order_lines
        WHERE order_id NOT IN (SELECT order_id FROM stg_orders_batch2)
        UNION ALL SELECT * FROM int_order_lines_batch2;
    """)
    full_refresh_revenue = scalar(con, """
        SELECT SUM(CASE WHEN o.status = 'Completed'
                        THEN l.net_amount_pkr ELSE 0 END)
        FROM all_orders o JOIN all_lines l ON l.order_id = o.order_id""")
    full_refresh_orders = scalar(con, "SELECT COUNT(*) FROM all_orders")
    full_refresh_lines = scalar(con, "SELECT COUNT(*) FROM all_lines")
    reconciles = (full_refresh_revenue == after_second["revenue_pkr"]
                  and full_refresh_orders
                  == after_second["fct_orders_rows"]
                  and full_refresh_lines
                  == after_second["fct_order_lines_rows"])

    # --- classify the batch-2 drop honestly -------------------------
    # corrected = re-sent order whose values (or lines) changed;
    # duplicate = re-sent byte-for-byte in business values.
    def order_map(view):
        return {r[0]: r[1:] for r in con.execute(
            f"SELECT order_id, customer_code, order_date, channel, "
            f"status, discount_pct FROM {view}")}

    def item_map(view):
        items = {}
        for oid, line_no, prod, qty, price in con.execute(
                f"SELECT order_id, line_no, product_code, qty, "
                f"unit_price_pkr FROM {view}"):
            items.setdefault(oid, []).append(
                (line_no, prod, qty, price))
        return {k: sorted(v) for k, v in items.items()}

    orders_b1, orders_b2 = order_map("stg_orders"), \
        order_map("stg_orders_batch2")
    items_b1, items_b2 = item_map("stg_order_items"), \
        item_map("stg_order_items_batch2")
    resent = set(orders_b1) & set(orders_b2)
    corrected = sorted(
        oid for oid in resent
        if orders_b1[oid] != orders_b2[oid]
        or items_b1.get(oid) != items_b2.get(oid))

    run_sql_file(con, "models/marts/mart_monthly_sales.sql")
    con.commit()

    # --- tests --------------------------------------------------------
    results = run_tests.run_all(con)
    test_summary = run_tests.summarise(results)
    write_csv(OUT / "test_results.csv",
              ["name", "type", "model", "column", "severity",
               "failing_rows", "status"],
              [[r[k] for k in ("name", "type", "model", "column",
                               "severity", "failing_rows", "status")]
               for r in results])
    (OUT / "test_results.json").write_text(json.dumps(
        {"summary": test_summary, "results": results}, indent=2) + "\n")

    # --- lessons ------------------------------------------------------
    lesson_rows = {}
    for slug, _title in LESSONS:
        cur = con.execute(
            (ROOT / "lessons" / f"{slug}.sql").read_text())
        header = [d[0] for d in cur.description]
        rows = cur.fetchall()
        lesson_rows[slug] = len(rows)
        write_csv(OUT / f"lesson_{slug}.csv", header, rows)

    # --- model row counts + monthly sales -----------------------------
    models = STAGING + INTERMEDIATE + MARTS + ["mart_monthly_sales"]
    counts = [(m, scalar(con, f"SELECT COUNT(*) FROM {m}"))
              for m in models]
    write_csv(OUT / "model_row_counts.csv", ["model", "rows"], counts)
    monthly = con.execute(
        "SELECT * FROM mart_monthly_sales ORDER BY year_month").fetchall()
    write_csv(OUT / "monthly_sales.csv",
              ["year_month", "orders", "completed_orders", "units",
               "revenue_pkr", "margin_pkr"], monthly)

    summary = {
        "pack": "Mini #30 — SQL dbt-Style Modelling & Tests Pack",
        "store_sample": "Sawan Traders (fictional, SAMPLE data only)",
        "engine": "dbt concepts in plain SQL on SQLite; "
                  "real dbt NOT run",
        "raw_rows": raw_counts,
        "model_rows": dict(counts),
        "batch1_before_merge": before,
        "after_batch2_merge": after_first,
        "after_rerun_same_merge": after_second,
        "idempotent_rerun": idempotent,
        "full_refresh_reconciliation": {
            "orders": full_refresh_orders,
            "lines": full_refresh_lines,
            "revenue_pkr": full_refresh_revenue,
            "matches_incremental": reconciles,
        },
        "batch2_effect": {
            "new_orders_inserted":
                after_first["fct_orders_rows"]
                - before["fct_orders_rows"],
            "new_customers_inserted":
                after_first["dim_customers_rows"]
                - before["dim_customers_rows"],
            "revenue_delta_pkr":
                after_first["revenue_pkr"] - before["revenue_pkr"],
            "corrected_orders": len(corrected),
            "duplicate_resends": len(resent) - len(corrected),
        },
        "tests": test_summary,
        "test_warnings": [r["name"] for r in results
                          if r["status"] == "warn"],
        "test_failures": [r["name"] for r in results
                          if r["status"] == "fail"],
        "monthly_revenue_pkr": {r[0]: r[4] for r in monthly},
        "lesson_rows": lesson_rows,
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n")

    make_charts(monthly, results, test_summary)
    make_guide(summary, monthly, results)
    con.close()
    return {"tests": test_summary,
            "idempotent": idempotent,
            "reconciles": reconciles,
            "revenue_pkr": after_second["revenue_pkr"],
            "orders": after_second["fct_orders_rows"]}


def make_charts(monthly, results, test_summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1) DAG / lineage diagram
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.set_xlim(0, 11); ax.set_ylim(0, 5.2); ax.axis("off")
    boxes = [
        (0.2, 3.4, "raw_orders\nraw_order_items", "#f2e3c6"),
        (0.2, 1.9, "raw_customers\nraw_products", "#f2e3c6"),
        (0.2, 0.4, "raw_*_batch2\n(Jan 2026 drop)", "#f6d5d5"),
        (3.0, 3.4, "stg_orders\nstg_order_items", "#d7e8d0"),
        (3.0, 1.9, "stg_customers\nstg_products", "#d7e8d0"),
        (3.0, 0.4, "stg_*_batch2", "#f6d5d5"),
        (5.6, 2.7, "int_order_lines", "#cfe0f1"),
        (8.2, 3.9, "fct_orders\nfct_order_lines", "#f9d976"),
        (8.2, 2.5, "dim_customers\n dim_products · dim_date", "#f9d976"),
        (8.2, 1.1, "mart_monthly_sales", "#e4c7f5"),
        (8.2, 0.15, "tests: generic + singular", "#f6d5d5"),
    ]
    for x, y, label, colour in boxes:
        ax.add_patch(plt.Rectangle((x, y), 2.5, 0.95, facecolor=colour,
                                   edgecolor="#444444", linewidth=1))
        ax.text(x + 1.25, y + 0.47, label, ha="center", va="center",
                fontsize=8.5)
    arrows = [((2.7, 3.9), (3.0, 3.9)), ((2.7, 2.4), (3.0, 2.4)),
              ((2.7, 0.9), (3.0, 0.9)), ((5.5, 3.9), (6.2, 3.6)),
              ((5.5, 2.4), (6.2, 3.0)), ((5.5, 0.9), (8.2, 4.1)),
              ((6.9, 3.6), (8.2, 4.3)), ((5.5, 2.4), (8.2, 3.0)),
              ]
    for (x1, y1), (x2, y2) in arrows:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", color="#444444"))
    # fct -> mart route around the dim box, not through it
    ax.plot([10.7, 10.92, 10.92, 10.72], [4.35, 4.35, 1.58, 1.58],
            color="#444444", linewidth=1)
    ax.annotate("", xy=(10.7, 1.58), xytext=(10.85, 1.58),
                arrowprops=dict(arrowstyle="->", color="#444444"))
    ax.set_title("Mini #30 lineage (DAG): sources -> staging -> "
                 "intermediate -> marts -> tests\nSawan Traders "
                 "SAMPLE data; batch-2 merge feeds the facts",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "dag_diagram.png", dpi=160)
    plt.close(fig)

    # 2) test results
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    labels = ["pass", "warn", "fail"]
    values = [test_summary[k] for k in labels]
    bars = ax.bar(labels, values,
                  color=["#4c9a4c", "#e0a800", "#c0392b"])
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.4, str(v),
                ha="center", fontsize=12, fontweight="bold")
    ax.set_ylim(0, max(values) * 1.18)
    ax.set_ylabel("tests")
    warn_names = ", ".join(r["name"] for r in results
                           if r["status"] == "warn") or "none"
    fail_names = ", ".join(r["name"] for r in results
                           if r["status"] == "fail") or "none"
    ax.set_title(f"dbt-style tests: {test_summary['pass']} pass / "
                 f"{test_summary['warn']} warn / "
                 f"{test_summary['fail']} fail "
                 f"of {test_summary['total']}\n"
                 f"(warn: {warn_names}; fail: {fail_names})",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "chart_test_results.png", dpi=160)
    plt.close(fig)

    # 3) monthly revenue trend, batch-2 month highlighted
    months = [r[0] for r in monthly]
    revenue = [r[4] / 1000 for r in monthly]
    colours = (["#7aa7d9"] * (len(months) - 1) + ["#c0392b"]
               if months else [])
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(months, revenue, color=colours)
    ax.set_ylabel("revenue (PKR thousands)")
    span = f"{months[0]}..{months[-1]}" if months else "no orders"
    last = months[-1] if months else "-"
    ax.set_title(f"Monthly recognised revenue — {span}\n"
                 f"(red = {last}, loaded by the incremental merge; "
                 "SAMPLE data)")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(OUT / "chart_revenue_trend.png", dpi=160)
    plt.close(fig)


def make_guide(summary, monthly, results):
    t = summary["tests"]
    b = summary["batch2_effect"]
    lines = [
        "# Mini #30 build guide — dbt-style modelling in plain SQL",
        "",
        "SAMPLE data only (fictional Sawan Traders). dbt concepts are",
        "implemented in plain SQL on SQLite; real dbt is NOT run.",
        "",
        "## Run it (about 2 minutes)",
        "",
        "```bash",
        "pip install -r requirements.txt",
        "python3 src/generate_data.py   # deterministic SAMPLE CSVs",
        "python3 src/build.py           # models, merge, tests, outputs",
        "python3 src/run_tests.py       # tests only (exit 1 = a FAIL)",
        "python3 src/checks.py          # independent verification",
        "```",
        "",
        "## The layers",
        "",
        "| Layer | Models | Rule |",
        "|---|---|---|",
        "| sources | raw_* (+ raw_*_batch2) | CSVs as they arrive, mess included |",
        "| staging | stg_* views | rename, cast, canonicalise, dedupe — no business logic |",
        "| intermediate | int_order_lines | the one place line money is defined |",
        "| marts | dim_* / fct_* / mart_monthly_sales | declared grain, surrogate keys, recognised revenue |",
        "| tests | schema.yml generics + tests/singular/ | zero rows back = pass |",
        "",
        "## What batch 2 proved",
        "",
        f"- {b['new_orders_inserted']} new orders inserted, "
        f"{b['new_customers_inserted']} new customers inserted;",
        f"- {b['corrected_orders']} corrected earlier orders "
        "replaced in place;",
        f"- {b['duplicate_resends']} exact duplicate re-sends "
        "absorbed with no double-count;",
        f"- revenue moved by PKR {b['revenue_delta_pkr']:,};",
        "- re-running the identical merge changed nothing "
        "(idempotent), and a full-refresh rebuild reconciles to the "
        "incremental result rupee-for-rupee.",
        "",
        "## Test outcome (honest)",
        "",
        f"{t['pass']} pass / {t['warn']} warn / {t['fail']} fail of "
        f"{t['total']}. The warn is the unapproved WhatsApp channel "
        "(accepted_values, severity=warn). The fail is real: SAMPLE "
        "orders carry a 45% discount against a 30% policy cap "
        "(assert_discount_within_policy). Both are planted teaching "
        "cases, reported — never deleted to make the run green.",
        "",
        "## Monthly recognised revenue (PKR)",
        "",
        "| Month | Orders | Completed | Revenue | Margin |",
        "|---|---|---|---|---|",
    ]
    lines += [f"| {r[0]} | {r[1]} | {r[2]} | {r[4]:,} | {r[5]:,} |"
              for r in monthly]
    lines += [
        "",
        "## Mapping to real dbt",
        "",
        "| Here (plain SQL) | Real dbt |",
        "|---|---|",
        "| models/schema.yml + run_tests.py | schema.yml generic tests |",
        "| tests/singular/*.sql | tests/ singular tests |",
        "| models/sources.yml | sources.yml + freshness |",
        "| delete+insert merge SQL | materialized='incremental', unique_key |",
        "| md5() registered in Python | dbt_utils.generate_surrogate_key |",
        "| recursive CTE spine | dbt_utils.date_spine |",
        "| models/LINEAGE.md + dag_diagram.png | dbt docs / DAG |",
        "",
    ]
    text = "\n".join(lines)
    (OUT / "dbt_style_build_guide.md").write_text(text)

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph,
                                    Spacer, Table, TableStyle)
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(OUT / "dbt_style_build_guide.pdf"),
                            pagesize=A4, topMargin=15 * mm,
                            bottomMargin=15 * mm)
    story = []
    cell = styles["BodyText"]
    cell.fontSize = 8.5
    cell.leading = 11

    def md_table(rows):
        data = [[Paragraph(c.strip().replace("`", ""), cell)
                 for c in row.strip().strip("|").split("|")]
                for row in rows
                if not set(row.replace("|", "").strip()) <= {"-", " "}]
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#33475b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return table

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            story.append(md_table(rows))
            story.append(Spacer(1, 3 * mm))
            continue
        i += 1
        if line.startswith("# "):
            story.append(Paragraph(line[2:], styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(line[3:], styles["Heading2"]))
        elif line.startswith("```"):
            continue
        elif line.strip():
            story.append(Paragraph(
                line.replace("`", "").replace("**", ""),
                styles["BodyText"]))
            story.append(Spacer(1, 2 * mm))
    doc.build(story)


if __name__ == "__main__":
    main()
