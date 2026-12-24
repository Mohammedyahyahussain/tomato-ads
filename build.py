"""Build the warehouse (warehouse.duckdb) from data/parquet using the SQL models, then run the tests.

    python build.py            # build + test
Models use dbt-style {{ ref('model') }} and {{ source('table') }} placeholders.
"""
import re, sys, pathlib, duckdb, yaml

ROOT = pathlib.Path(__file__).parent
DB = ROOT / "warehouse.duckdb"
ORDER = [  # build order (dependencies first)
    "staging/stg_orders", "staging/stg_ad_clicks", "staging/stg_ad_impressions", "staging/stg_campaigns",
    "staging/stg_restaurants", "staging/stg_sessions", "staging/stg_calendar",
    "marts/dim_date", "marts/dim_city", "marts/dim_restaurant", "marts/dim_campaign",
    "marts/fct_ad_clicks", "marts/fct_ad_impressions", "marts/fct_orders", "marts/fct_sessions",
    "marts/agg_city_day", "marts/agg_restaurant_week", "marts/data_quality_log",
]

def render(sql: str) -> str:
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    def src(name):  # big tables are split into parts (data/parquet/<table>/part-N.parquet) to keep files small
        d = ROOT / "data/parquet" / name
        return str(d / "*.parquet") if d.is_dir() else str(ROOT / "data/parquet" / f"{name}.parquet")
    return re.sub(r"\{\{\s*source\('(\w+)'\)\s*\}\}", lambda m: src(m.group(1)), sql)

def build():
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(str(DB))
    for m in ORDER:
        name = m.split("/")[1]
        con.execute(f"create or replace table {name} as {render((ROOT / 'models' / f'{m}.sql').read_text())}")
        print(f"built {name:24s} {con.execute(f'select count(*) from {name}').fetchone()[0]:>9,} rows")
    return con

def test_sql(model, col, test):
    if test == "unique":
        return f"select {col} from {model} where {col} is not null group by 1 having count(*) > 1"
    if test == "not_null":
        return f"select * from {model} where {col} is null"
    kind, cfg = next(iter(test.items()))
    if kind == "relationships":
        return f"select a.{col} from {model} a left join {cfg['to']} b on a.{col} = b.{cfg['field']} where a.{col} is not null and b.{cfg['field']} is null"
    if kind == "accepted_values":
        vals = ", ".join(f"'{v}'" for v in cfg["values"])
        return f"select * from {model} where {col} not in ({vals})"
    if kind == "accepted_range":
        conds = []
        if "min" in cfg: conds.append(f"{col} < {cfg['min']}")
        if "max" in cfg: conds.append(f"{col} > {cfg['max']}")
        return f"select * from {model} where {' or '.join(conds)}"
    raise ValueError(test)

def run_tests(con):
    spec = yaml.safe_load((ROOT / "models/schema.yml").read_text())
    results = []
    for m in spec["models"]:
        model = m["name"]
        for c in m.get("columns", []):
            for t in c.get("tests", []):
                label = t if isinstance(t, str) else next(iter(t))
                results.append((model, c["name"], label, test_sql(model, c["name"], t)))
        for t in m.get("tests", []):
            kind, cfg = next(iter(t.items()))
            if kind == "unique_combination":
                cols = ", ".join(cfg)
                results.append((model, cols, "unique_combination", f"select {cols} from {model} group by all having count(*) > 1"))
            elif kind == "expression":
                results.append((model, cfg, "expression", f"select * from {model} where not ({cfg})"))
    failed = 0
    lines = ["| model | column | test | failing rows | result |", "|---|---|---|---|---|"]
    for model, col, label, sql in results:
        n = con.execute(f"select count(*) from ({sql})").fetchone()[0]
        failed += n > 0
        lines.append(f"| {model} | {col} | {label} | {n} | {'PASS' if n == 0 else 'FAIL'} |")
    (ROOT / "docs/test_results.md").write_text("# Model test results\n\n" + "\n".join(lines) + f"\n\n{len(results)} tests, {failed} failed.\n")
    print(f"{len(results)} tests, {failed} failed")
    return failed

if __name__ == "__main__":
    con = build()
    failed = run_tests(con)
    con.close()
    sys.exit(1 if failed else 0)
