"""dbt-style test runner for Mini #30 (plain SQL on SQLite).

Reads models/schema.yml, generates the four generic tests
(unique / not_null / relationships / accepted_values) as SQL, runs
them plus every tests/singular/*.sql file, and reports
pass / warn / fail exactly the way dbt does:

  * a test query returning 0 rows  -> PASS
  * rows returned, severity: warn  -> WARN  (build continues)
  * rows returned, severity: error -> FAIL  (reported, never hidden)

Honest scope: this is dbt's *concepts* re-implemented in ~150 lines
of Python + SQL. Real dbt is NOT run anywhere in this pack.

Run standalone against the built DB:  python3 src/run_tests.py
Exit code 1 if any error-severity test fails (dbt behaviour).
"""

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def md5_key(value):
    """Surrogate key; NULL natural key stays NULL (never md5('None'))."""
    if value is None:
        return None
    return hashlib.md5(str(value).encode()).hexdigest()


def connect(db_path):
    con = sqlite3.connect(db_path)
    con.create_function("md5", 1, md5_key)
    return con


def generic_sql(model, column, test):
    """Compile one schema.yml test entry to (name, sql, severity)."""
    if isinstance(test, str):
        kind, cfg = test, {}
    else:
        kind, cfg = next(iter(test.items()))
        cfg = cfg or {}
    severity = cfg.get("severity", "error")
    if severity not in ("warn", "error"):
        raise ValueError(
            f"bad severity {severity!r} for {model}.{column} "
            "(expected 'warn' or 'error')")
    if kind == "unique":
        sql = (f"SELECT {column}, COUNT(*) AS n FROM {model} "
               f"WHERE {column} IS NOT NULL "
               f"GROUP BY {column} HAVING COUNT(*) > 1")
    elif kind == "not_null":
        sql = f"SELECT * FROM {model} WHERE {column} IS NULL"
    elif kind == "relationships":
        if "to" not in cfg or "field" not in cfg:
            raise ValueError(
                f"relationships test on {model}.{column} "
                "needs 'to' and 'field'")
        sql = (f"SELECT {model}.{column} FROM {model} "
               f"LEFT JOIN {cfg['to']} "
               f"ON {model}.{column} = {cfg['to']}.{cfg['field']} "
               f"WHERE {model}.{column} IS NOT NULL "
               f"AND {cfg['to']}.{cfg['field']} IS NULL")
    elif kind == "accepted_values":
        if not cfg.get("values"):
            raise ValueError(
                f"accepted_values test on {model}.{column} "
                "needs a non-empty 'values' list")
        vals = ", ".join("'" + str(v).replace("'", "''") + "'"
                         for v in cfg["values"])
        sql = f"SELECT * FROM {model} WHERE {column} NOT IN ({vals})"
    else:
        raise ValueError(f"unknown generic test: {kind}")
    return f"{kind}_{model}_{column}", kind, sql, severity


def collect_tests():
    schema = yaml.safe_load(
        (ROOT / "models" / "schema.yml").read_text())
    if not isinstance(schema, dict) or not schema.get("models"):
        raise ValueError("models/schema.yml declares no models")
    tests = []
    for model in schema["models"]:
        for col in model.get("columns", []):
            for test in col.get("tests", []):
                name, kind, sql, sev = generic_sql(
                    model["name"], col["name"], test)
                tests.append({"name": name, "type": kind,
                              "model": model["name"],
                              "column": col["name"], "sql": sql,
                              "severity": sev})
    for path in sorted((ROOT / "tests" / "singular").glob("*.sql")):
        text = path.read_text()
        severity = "error"
        for line in text.splitlines():
            stripped = line.strip().lower()
            if stripped.startswith("--") and "severity:" in stripped:
                severity = stripped.split("severity:", 1)[1].strip()
        if severity not in ("warn", "error"):
            raise ValueError(
                f"bad severity {severity!r} in {path.name} "
                "(expected 'warn' or 'error')")
        tests.append({"name": path.stem, "type": "singular",
                      "model": "-", "column": "-", "sql": text,
                      "severity": severity})
    return tests


def run_all(con):
    results = []
    for t in collect_tests():
        failing = len(con.execute(t["sql"]).fetchall())
        status = ("pass" if failing == 0
                  else "warn" if t["severity"] == "warn" else "fail")
        results.append({**{k: t[k] for k in
                           ("name", "type", "model", "column",
                            "severity")},
                        "failing_rows": failing, "status": status})
    names = [r["name"] for r in results]
    if len(names) != len(set(names)):
        dupes = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(f"duplicate test names: {dupes}")
    return results


def summarise(results):
    return {
        "total": len(results),
        "pass": sum(r["status"] == "pass" for r in results),
        "warn": sum(r["status"] == "warn" for r in results),
        "fail": sum(r["status"] == "fail" for r in results),
    }


def main():
    db_path = ROOT / "data" / "demo.db"
    if not db_path.exists():
        print("FAIL: data/demo.db not found — "
              "run python3 src/build.py first")
        return 2
    con = connect(db_path)
    try:
        results = run_all(con)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 2
    for r in results:
        print(f"{r['status'].upper():4}  {r['name']}"
              f"  (failing rows: {r['failing_rows']})")
    print(json.dumps(summarise(results)))
    return 1 if any(r["status"] == "fail" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
