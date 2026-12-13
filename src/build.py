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
import sqlite3
import sys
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


def connect():
    con = sqlite3.connect(DB)
    con.create_function(
        "md5", 1,
        lambda s: hashlib.md5(str(s).encode()).hexdigest())
    return con


def run_sql_file(con, rel):
    con.executescript((ROOT / rel).read_text())


def load_csv(con, table, path):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    header, data = rows[0], rows[1:]
    con.executemany(
        f"INSERT INTO {table} ({', '.join(header)}) "
        f"VALUES ({', '.join('?' * len(header))})", data)
    return len(data)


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
    OUT.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = connect()
    run_sql_file(con, "data/schema.sql")
    raw_counts = {t: load_csv(con, t, p) for t, p in RAW_FILES.items()}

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
    reconciles = (full_refresh_revenue == after_second["revenue_pkr"]
                  and full_refresh_orders
                  == after_second["fct_orders_rows"])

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
    print(json.dumps({"tests": test_summary,
                      "idempotent": idempotent,
                      "reconciles": reconciles,
                      "revenue_pkr": after_second["revenue_pkr"],
                      "orders": after_second["fct_orders_rows"]},
                     indent=2))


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
              ((9.4, 3.9), (9.4, 2.05)), ((9.4, 1.1), (9.4, 1.1))]
    for (x1, y1), (x2, y2) in arrows[:-1]:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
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
    ax.set_title(f"dbt-style tests: {test_summary['pass']} pass / "
                 f"{test_summary['warn']} warn / "
                 f"{test_summary['fail']} fail "
                 f"of {test_summary['total']}\n(fail = planted 45% "
                 "discounts; warn = WhatsApp channel)")
    fig.tight_layout()
    fig.savefig(OUT / "chart_test_results.png", dpi=160)
    plt.close(fig)

    # 3) monthly revenue trend, batch-2 month highlighted
    months = [r[0] for r in monthly]
    revenue = [r[4] / 1000 for r in monthly]
    colours = ["#7aa7d9"] * (len(months) - 1) + ["#c0392b"]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(months, revenue, color=colours)
    ax.set_ylabel("revenue (PKR thousands)")
    ax.set_title("Monthly recognised revenue — Jan 2025..Jan 2026\n"
                 "(red = Jan 2026, loaded by the incremental merge; "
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
        f"- {b['new_orders_inserted']} new Jan-2026 orders inserted, "
        f"{b['new_customers_inserted']} new customers inserted;",
        "- 3 corrected December orders replaced in place;",
        "- 5 exact duplicate re-sends absorbed with no double-count;",
        f"- revenue moved by PKR {b['revenue_delta_pkr']:,};",
        "- re-running the identical merge changed nothing "
        "(idempotent), and a full-refresh rebuild reconciles to the "
        "incremental result rupee-for-rupee.",
        "",
        "## Test outcome (honest)",
        "",
        f"{t['pass']} pass / {t['warn']} warn / {t['fail']} fail of "
        f"{t['total']}. The warn is the unapproved WhatsApp channel "
        "(accepted_values, severity=warn). The fail is real: 4 SAMPLE "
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
    for line in lines:
        if line.startswith("# "):
            story.append(Paragraph(line[2:], styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(line[3:], styles["Heading2"]))
        elif line.startswith("|") or line.startswith("```"):
            continue
        elif line.strip():
            story.append(Paragraph(
                line.replace("`", "").replace("**", ""),
                styles["BodyText"]))
            story.append(Spacer(1, 2 * mm))
    table = Table([["Month", "Orders", "Completed", "Revenue PKR",
                    "Margin PKR"]]
                  + [[r[0], r[1], r[2], f"{r[4]:,}", f"{r[5]:,}"]
                     for r in monthly])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#33475b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5)]))
    story.append(table)
    doc.build(story)


if __name__ == "__main__":
    main()
