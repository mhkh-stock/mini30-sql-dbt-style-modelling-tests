"""Independent checks for Mini #30 — SQL dbt-Style Modelling &
Tests Pack.

Recomputes EVERY headline number from data/raw/*_SAMPLE.csv with
the standard library only, re-implementing the staging cleaning
rules and money definitions in Python, then compares against the
built SQLite DB, outputs/, summary.json and README.md. Also proves
the generator is deterministic and the build reproducible.

Note the distinction: the pack's own dbt-style tests include one
planted FAIL and one WARN (honest data-quality findings). THIS
suite must be all-pass — any failure here is a build bug.

Run: python3 src/checks.py   (exit 0 = all checks pass)
"""

import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"
PY = sys.executable

PASSED, FAILED = 0, []


def check(name, ok, detail=""):
    global PASSED
    if ok:
        PASSED += 1
    else:
        FAILED.append(f"{name} :: {detail}")


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def canon(text, mapping):
    return mapping.get(text.strip().lower(), text.strip())


CITY = {c.lower(): c for c in
        ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
         "Multan", "Peshawar", "Quetta", "Sialkot", "Gujranwala"]}
CHANNEL = {"in-store": "In-Store", "online": "Online",
           "phone": "Phone", "whatsapp": "WhatsApp"}
STATUS = {"completed": "Completed", "cancelled": "Cancelled",
          "returned": "Returned"}
CATEGORY = {c.lower(): c for c in
            ["Electronics", "Furniture", "Kitchen", "Stationery"]}
SEGMENT = {"retail": "Retail", "wholesale": "Wholesale"}


def clean_order(r):
    d = r["order_date"]
    if "/" in d:
        dd, mm, yyyy = d.split("/")
        d = f"{yyyy}-{mm}-{dd}"
    return {**r, "order_date": d,
            "channel": canon(r["channel"], CHANNEL),
            "status": canon(r["status"], STATUS),
            "discount_pct": float(r["discount_pct"])}


def main():
    customers = rows(RAW / "customers_SAMPLE.csv")
    products = rows(RAW / "products_SAMPLE.csv")
    orders1 = [clean_order(r) for r in rows(RAW / "orders_SAMPLE.csv")]
    items1 = rows(RAW / "order_items_SAMPLE.csv")
    cust2 = rows(RAW / "batch2" / "customers_batch2_SAMPLE.csv")
    orders2 = [clean_order(r) for r in
               rows(RAW / "batch2" / "orders_batch2_SAMPLE.csv")]
    items2 = rows(RAW / "batch2" / "order_items_batch2_SAMPLE.csv")
    summary = json.loads((OUT / "summary.json").read_text())
    readme = (ROOT / "README.md").read_text()

    # ---------- raw layer ----------
    check("raw customers 246", len(customers) == 246)
    check("raw products 24", len(products) == 24)
    check("raw orders batch1 1017", len(orders1) == 1017)
    check("raw items batch1 2021", len(items1) == 2021)
    check("raw customers batch2 8", len(cust2) == 8)
    check("raw orders batch2 103", len(orders2) == 103)
    check("raw items batch2 199", len(items2) == 199)
    check("summary raw_rows match",
          summary["raw_rows"] == {
              "raw_customers": 246, "raw_products": 24,
              "raw_orders": 1017, "raw_order_items": 2021,
              "raw_customers_batch2": 8, "raw_orders_batch2": 103,
              "raw_order_items_batch2": 199})
    check("batch1 months Jan-Dec 2025",
          {o["order_date"][:7] for o in orders1}
          == {f"2025-{m:02d}" for m in range(1, 13)})
    check("batch2 new orders are Jan 2026",
          sum(o["order_date"].startswith("2026-01")
              for o in orders2) == 95)
    _b1 = {o["order_id"]: o for o in orders1}
    _resent = [o for o in orders2 if o["order_id"] in _b1]
    _changed = [o for o in _resent if any(
        o[k] != _b1[o["order_id"]][k] for k in
        ("customer_code", "order_date", "channel", "status",
         "discount_pct"))]
    check("batch2: 3 corrections really change values",
          len(_changed) == 3, str([o["order_id"] for o in _changed]))
    check("batch2: 5 duplicate re-sends are identical",
          len(_resent) - len(_changed) == 5)
    check("batch2 corrections+dupes are 2025 orders",
          sum(o["order_date"].startswith("2025-")
              for o in orders2) == 8)
    # counted on final unique orders: batch 2 re-sends some of both
    _final = {o["order_id"]: o for o in orders1}
    _final.update({o["order_id"]: o for o in orders2})
    check("planted WhatsApp orders = 11 (final)",
          sum(o["channel"] == "WhatsApp"
              for o in _final.values()) == 11)
    check("planted 45% discount orders = 4 (final)",
          sum(o["discount_pct"] == 0.45
              for o in _final.values()) == 4)
    check("product prices are comma text in raw",
          all("," in p["unit_price_pkr"] or
              int(p["unit_price_pkr"]) < 1000 for p in products))
    check("4 categories", {canon(p["category"], CATEGORY)
                           for p in products}
          == {"Electronics", "Furniture", "Kitchen", "Stationery"})
    check("10 cities after cleaning",
          len({canon(c["city"], CITY) for c in customers}) == 10)

    # dedupe-latest customers (python re-implementation)
    latest = {}
    for c in customers:
        k = c["customer_code"]
        if k not in latest or c["_loaded_at"] > latest[k]["_loaded_at"]:
            latest[k] = c
    check("staged customers 240", len(latest) == 240)
    for code, city in [("CUST-021", "Islamabad"),
                       ("CUST-022", "Lahore"), ("CUST-023", "Karachi")]:
        check(f"SCD1 latest city {code}={city}",
              canon(latest[code]["city"], CITY) == city)

    # ---------- money recompute (independent) ----------
    cost = {p["product_code"]: int(p["unit_cost_pkr"]) for p in products}

    def order_totals(orders, items):
        by_id = {o["order_id"]: o for o in orders}
        agg = {}
        for it in items:
            o = by_id[it["order_id"]]
            qty, price = int(it["qty"]), int(it["unit_price_pkr"])
            # SQLite ROUND is half-away-from-zero, not bankers
            net = int(qty * price * (1 - o["discount_pct"]) + 0.5)
            a = agg.setdefault(o["order_id"], {
                "order": o, "lines": 0, "units": 0, "gross": 0,
                "net": 0, "cost": 0})
            a["lines"] += 1
            a["units"] += qty
            a["gross"] += qty * price
            a["net"] += net
            a["cost"] += qty * cost[it["product_code"]]
        for a in agg.values():
            done = a["order"]["status"] == "Completed"
            a["revenue"] = a["net"] if done else 0
            a["margin"] = (a["net"] - a["cost"]) if done else 0
        return agg

    agg1 = order_totals(orders1, items1)
    # final state: batch2 replaces same order_id, adds the rest
    final_orders = {o["order_id"]: o for o in orders1}
    final_orders.update({o["order_id"]: o for o in orders2})
    b2_ids = {o["order_id"] for o in orders2}
    final_items = [i for i in items1 if i["order_id"] not in b2_ids] \
        + items2
    agg = order_totals(list(final_orders.values()), final_items)

    check("final orders 1112", len(agg) == 1112)
    check("final lines 2202", len(final_items) == 2202)
    revenue = sum(a["revenue"] for a in agg.values())
    margin = sum(a["margin"] for a in agg.values())
    check("revenue recomputed = 41,164,249", revenue == 41164249,
          str(revenue))
    check("margin recomputed = 7,507,509", margin == 7507509)
    check("batch1 revenue = 37,558,513",
          sum(a["revenue"] for a in agg1.values()) == 37558513)
    check("summary after-merge revenue",
          summary["after_batch2_merge"]["revenue_pkr"] == revenue)
    check("summary idempotent true",
          summary["idempotent_rerun"] is True
          and summary["after_batch2_merge"]
          == summary["after_rerun_same_merge"])
    check("summary reconciliation matches",
          summary["full_refresh_reconciliation"]
          == {"orders": 1112, "lines": 2202,
              "revenue_pkr": revenue,
              "matches_incremental": True})
    check("batch2 effect",
          summary["batch2_effect"] == {
              "new_orders_inserted": 95, "new_customers_inserted": 8,
              "revenue_delta_pkr": 3605736,
              "corrected_orders": 3, "duplicate_resends": 5})

    monthly = defaultdict(lambda: [0, 0, 0, 0])
    for a in agg.values():
        m = monthly[a["order"]["order_date"][:7]]
        m[0] += 1
        m[1] += a["order"]["status"] == "Completed"
        m[2] += a["revenue"]
        m[3] += a["margin"]
    check("13 months final", len(monthly) == 13)
    shipped_monthly = {r["year_month"]: r
                       for r in rows(OUT / "monthly_sales.csv")}
    for month in sorted(monthly):
        o, c, rev, mar = monthly[month]
        s = shipped_monthly[month]
        check(f"monthly {month} orders", int(s["orders"]) == o)
        check(f"monthly {month} completed",
              int(s["completed_orders"]) == c)
        check(f"monthly {month} revenue", int(s["revenue_pkr"]) == rev)
        check(f"monthly {month} margin", int(s["margin_pkr"]) == mar)
        check(f"summary monthly {month}",
              summary["monthly_revenue_pkr"][month] == rev)

    for status in ["Completed", "Cancelled", "Returned"]:
        sel = [a for a in agg.values()
               if a["order"]["status"] == status]
        check(f"status {status} orders>0", len(sel) > 0)
        if status != "Completed":
            check(f"status {status} revenue 0",
                  sum(a["revenue"] for a in sel) == 0)
    for channel in ["In-Store", "Online", "Phone", "WhatsApp"]:
        sel = [a for a in agg.values()
               if a["order"]["channel"] == channel]
        check(f"channel {channel} present", len(sel) > 0,
              str(len(sel)))

    # ---------- DB state ----------
    con = sqlite3.connect(ROOT / "data" / "demo.db")
    con.create_function(
        "md5", 1, lambda s: hashlib.md5(str(s).encode()).hexdigest())
    for model, expected in summary["model_rows"].items():
        got = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
        check(f"db rows {model}={expected}", got == expected, str(got))
    check("db fct revenue", con.execute(
        "SELECT SUM(revenue_pkr) FROM fct_orders").fetchone()[0]
        == revenue)
    check("db line revenue reconciles", con.execute(
        "SELECT SUM(revenue_pkr) FROM fct_order_lines").fetchone()[0]
        == revenue)
    check("db mart revenue reconciles", con.execute(
        "SELECT SUM(revenue_pkr) FROM mart_monthly_sales"
    ).fetchone()[0] == revenue)
    check("dim_date spine 396 days 2025-01-01..2026-01-31",
          con.execute("SELECT MIN(date_day), MAX(date_day), COUNT(*) "
                      "FROM dim_date").fetchone()
          == ("2025-01-01", "2026-01-31", 396))
    check("surrogate key = md5(natural)",
          con.execute("SELECT customer_key FROM dim_customers "
                      "WHERE customer_code='CUST-001'").fetchone()[0]
          == hashlib.md5(b"CUST-001").hexdigest())
    check("no orphan customer keys", con.execute(
        "SELECT COUNT(*) FROM fct_orders f LEFT JOIN dim_customers d "
        "ON d.customer_key=f.customer_key "
        "WHERE d.customer_key IS NULL").fetchone()[0] == 0)
    check("no orphan product keys", con.execute(
        "SELECT COUNT(*) FROM fct_order_lines l "
        "LEFT JOIN dim_products d ON d.product_key=l.product_key "
        "WHERE d.product_key IS NULL").fetchone()[0] == 0)
    check("fct_orders grain unique", con.execute(
        "SELECT COUNT(*) FROM (SELECT order_id FROM fct_orders "
        "GROUP BY order_id HAVING COUNT(*)>1)").fetchone()[0] == 0)
    check("fct lines grain unique", con.execute(
        "SELECT COUNT(*) FROM (SELECT order_id, line_no "
        "FROM fct_order_lines GROUP BY order_id, line_no "
        "HAVING COUNT(*)>1)").fetchone()[0] == 0)
    # every final order's revenue matches python recompute (sample all)
    db_rev = dict(con.execute(
        "SELECT order_id, revenue_pkr FROM fct_orders"))
    mism = [oid for oid, a in agg.items()
            if db_rev.get(oid) != a["revenue"]]
    check("every order revenue matches recompute", not mism,
          str(mism[:5]))
    check("db order count matches recompute", len(db_rev) == len(agg))

    # ---------- tests ----------
    tresults = rows(OUT / "test_results.csv")
    check("70 tests shipped", len(tresults) == 70)
    check("test summary 68/1/1",
          summary["tests"] == {"total": 70, "pass": 68,
                               "warn": 1, "fail": 1})
    by_name = {r["name"]: r for r in tresults}
    check("warn is accepted_values channel, 11 rows",
          by_name["accepted_values_fct_orders_channel"]["status"]
          == "warn"
          and int(by_name["accepted_values_fct_orders_channel"]
                  ["failing_rows"]) == 11)
    check("fail is discount policy, 4 rows",
          by_name["assert_discount_within_policy"]["status"] == "fail"
          and int(by_name["assert_discount_within_policy"]
                  ["failing_rows"]) == 4)
    check("all other tests pass",
          all(r["status"] == "pass" for r in tresults
              if r["name"] not in
              ("accepted_values_fct_orders_channel",
               "assert_discount_within_policy")))
    for r in tresults:
        check(f"test {r['name']} status consistent",
              (int(r["failing_rows"]) == 0) == (r["status"] == "pass"))
    check("63 generic + 7 singular",
          sum(r["type"] != "singular" for r in tresults) == 63
          and sum(r["type"] == "singular" for r in tresults) == 7)
    for kind in ["unique", "not_null", "relationships",
                 "accepted_values"]:
        check(f"generic kind {kind} present",
              any(r["type"] == kind for r in tresults))
    tj = json.loads((OUT / "test_results.json").read_text())
    check("test_results.json summary matches",
          tj["summary"] == summary["tests"]
          and len(tj["results"]) == 70)
    # Re-run every declared test against the DB and compare with
    # the shipped results: mutating a fact row (discount, status)
    # must fail this suite, not sail through on shipped CSVs.
    sys.path.insert(0, str(ROOT / "src"))
    import run_tests as _rt
    _rerun = {r["name"]: r for r in _rt.run_all(con)}
    check("rerun covers every shipped test",
          set(_rerun) == set(by_name))
    for _name, _shipped in by_name.items():
        _again = _rerun.get(_name, {})
        check(f"test {_name} re-derived from DB",
              _again.get("status") == _shipped["status"]
              and _again.get("failing_rows")
              == int(_shipped["failing_rows"]),
              f"{_again} vs {_shipped}")
    schema_yml = (ROOT / "models" / "schema.yml").read_text()
    for token in ["unique", "not_null", "relationships",
                  "accepted_values", "severity: warn"]:
        check(f"schema.yml declares {token}", token in schema_yml)

    # ---------- lessons ----------
    lesson_files = sorted((ROOT / "lessons").glob("*.sql"))
    check("10 lesson SQL files", len(lesson_files) == 10)
    for lf in lesson_files:
        out_csv = OUT / f"lesson_{lf.stem}.csv"
        check(f"lesson output exists {lf.stem}", out_csv.exists())
        cur = con.execute(lf.read_text())
        db_rows = cur.fetchall()
        shipped = rows(out_csv)
        check(f"lesson {lf.stem} row count",
              len(shipped) == len(db_rows)
              == summary["lesson_rows"][lf.stem])
        check(f"lesson {lf.stem} header",
              list(shipped[0].keys()) == [d[0] for d in cur.description]
              if shipped else True)
        check(f"lesson {lf.stem} values match DB",
              [[str(v) for v in row] for row in db_rows]
              == [list(r.values()) for r in shipped])

    # ---------- files / docs / honesty ----------
    for rel in ["README.md", "LICENSE", "requirements.txt",
                ".gitignore", "data/README.md", "data/schema.sql",
                "models/schema.yml", "models/sources.yml",
                "models/LINEAGE.md", "macros/generic_tests.sql",
                "src/generate_data.py", "src/build.py",
                "src/run_tests.py", "src/checks.py",
                "outputs/summary.json", "outputs/test_results.csv",
                "outputs/test_results.json", "outputs/monthly_sales.csv",
                "outputs/model_row_counts.csv",
                "outputs/dag_diagram.png",
                "outputs/chart_test_results.png",
                "outputs/chart_revenue_trend.png",
                "outputs/dbt_style_build_guide.md",
                "outputs/dbt_style_build_guide.pdf"]:
        check(f"file exists {rel}", (ROOT / rel).exists())
    for png in ["dag_diagram.png", "chart_test_results.png",
                "chart_revenue_trend.png"]:
        check(f"{png} is a real PNG",
              (OUT / png).read_bytes()[:8]
              == b"\x89PNG\r\n\x1a\n")
    check("guide pdf header",
          (OUT / "dbt_style_build_guide.pdf").read_bytes()[:5]
          == b"%PDF-")
    check("LICENSE is canonical 270 bytes",
          len((ROOT / "LICENSE").read_bytes()) == 270)
    check(".gitignore excludes demo.db",
          "demo.db" in (ROOT / ".gitignore").read_text())
    for needle in ["41,164,249", "7,507,509", "68 pass / 1 warn / 1 fail",
                   "1,112", "2,202", "SAMPLE", "Real dbt is NOT run",
                   "Sawan Traders", "3,605,736"]:
        check(f"README carries '{needle}'", needle in readme)
    guide = (OUT / "dbt_style_build_guide.md").read_text()
    check("guide carries test outcome + delta",
          "68 pass / 1 warn / 1 fail" in guide
          and "3,605,736" in guide)

    for month in sorted(monthly):
        check(f"guide carries {month} revenue",
              f"{monthly[month][2]:,}" in guide)
    # PDF: monthly table must sit under its own heading, before
    # the dbt-mapping section (content-stream order = draw order)
    import base64 as _b64
    import re as _re
    import zlib as _zlib
    _pdf = (OUT / "dbt_style_build_guide.pdf").read_bytes()
    _text = b""
    for _stream in _re.findall(rb"stream\r?\n(.*?)~>endstream",
                               _pdf, _re.S):
        try:
            _text += _zlib.decompress(
                _b64.a85decode(b"<~" + _stream + b"~>", adobe=True))
        except Exception:
            pass
    check("guide pdf monthly table before mapping section",
          0 < _text.find(b"Monthly recognised")
          < _text.find(b"Mapping to real dbt"),
          f"{_text.find(b'Monthly recognised')} vs "
          f"{_text.find(b'Mapping to real dbt')}")

    # loader + runner regression units (variant-proofed bugs)
    import build as _build
    import tempfile as _tf

    def _loader_case(name, header, row, expect_fail):
        with _tf.TemporaryDirectory() as _td:
            _path = Path(_td) / "orders_batch2_SAMPLE.csv"
            _path.write_text(",".join(header) + "\n"
                             + ",".join(row) + "\n")
            try:
                _build.read_csv_validated("raw_orders_batch2", _path)
                _failed = False
            except SystemExit:
                _failed = True
            check(f"loader {name}", _failed == expect_fail)

    _hdr = _build.EXPECTED_COLUMNS["raw_orders_batch2"]
    _row = ["ORD-1", "CUST-001", "2026-01-05", "Online",
            "Completed", "0.10", "2026-02-01 02:00:00"]
    _loader_case("accepts valid row", _hdr, _row, False)
    _loader_case("accepts reordered columns",
                 list(reversed(_hdr)), list(reversed(_row)), False)
    _loader_case("rejects missing column", _hdr[:-1], _row[:-1], True)
    _loader_case("rejects extra column",
                 _hdr + ["note"], _row + ["x"], True)
    _bad = list(_row); _bad[5] = "abc"
    _loader_case("rejects non-numeric discount", _hdr, _bad, True)
    _bad = list(_row); _bad[5] = "-0.50"
    _loader_case("rejects negative discount", _hdr, _bad, True)
    _bad = list(_row); _bad[2] = "2026-13-45"
    _loader_case("rejects impossible date", _hdr, _bad, True)
    _bad = list(_row); _bad[2] = "5/1/2026"
    _loader_case("rejects single-digit DD/MM date", _hdr, _bad, True)
    _bad = list(_row); _bad[1] = ""
    _loader_case("rejects empty customer key", _hdr, _bad, True)
    try:
        _rt.generic_sql("fct_orders", "channel",
                        {"accepted_values": {
                            "values": ["Online"],
                            "severity": "warning"}})
        check("runner rejects bad severity", False)
    except ValueError:
        check("runner rejects bad severity", True)
    check("md5 of NULL key stays NULL", _rt.md5_key(None) is None)

    # category + channel revenue: python vs DB
    cat_of = {p["product_code"]: canon(p["category"], CATEGORY)
              for p in products}
    cat_rev = defaultdict(int)
    for it in final_items:
        o = final_orders[it["order_id"]]
        if o["status"] == "Completed":
            cat_rev[cat_of[it["product_code"]]] += int(
                int(it["qty"]) * int(it["unit_price_pkr"])
                * (1 - o["discount_pct"]) + 0.5)
    db_cat = dict(con.execute(
        "SELECT d.category, SUM(l.revenue_pkr) FROM fct_order_lines l "
        "JOIN dim_products d ON d.product_key = l.product_key "
        "GROUP BY d.category"))
    for cat in ["Electronics", "Furniture", "Kitchen", "Stationery"]:
        check(f"category revenue {cat}", db_cat[cat] == cat_rev[cat],
              f"{db_cat[cat]} vs {cat_rev[cat]}")
    check("category revenue sums to total",
          sum(cat_rev.values()) == revenue)
    chan_rev = defaultdict(int)
    for a in agg.values():
        chan_rev[a["order"]["channel"]] += a["revenue"]
    db_chan = dict(con.execute(
        "SELECT channel, SUM(revenue_pkr) FROM fct_orders "
        "GROUP BY channel"))
    for ch in ["In-Store", "Online", "Phone", "WhatsApp"]:
        check(f"channel revenue {ch}", db_chan[ch] == chan_rev[ch])
    check("channel revenue sums to total",
          sum(chan_rev.values()) == revenue)
    for rel in sorted(str(p.relative_to(ROOT)) for p in
                      (ROOT / "models").rglob("*.sql")):
        check(f"model file {rel}", (ROOT / rel).stat().st_size > 0)
    for rel in sorted(str(p.relative_to(ROOT)) for p in
                      (ROOT / "tests").rglob("*.sql")):
        check(f"singular test file {rel}",
              "severity" in (ROOT / rel).read_text())

    # ---------- determinism + reproducibility ----------
    def digest(paths):
        h = hashlib.sha256()
        for p in paths:
            h.update(p.read_bytes())
        return h.hexdigest()

    raw_files = sorted(RAW.rglob("*_SAMPLE.csv"))
    before = digest(raw_files)
    subprocess.run([PY, str(ROOT / "src" / "generate_data.py")],
                   check=True, capture_output=True)
    check("generator deterministic", digest(raw_files) == before)

    out_text = sorted(p for p in OUT.iterdir()
                      if p.suffix in (".csv", ".json", ".md"))
    before = digest(out_text)
    subprocess.run([PY, str(ROOT / "src" / "build.py")],
                   check=True, capture_output=True)
    check("build reproducible (text outputs identical)",
          digest(out_text) == before)

    print(f"checks passed: {PASSED}, failed: {len(FAILED)}")
    for f in FAILED:
        print("FAIL", f)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
