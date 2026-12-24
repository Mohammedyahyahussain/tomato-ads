"""Run every analysis/sql/qNN_*.sql against warehouse.duckdb and print / save the results."""
import pathlib, duckdb, json
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)
out = {}
for f in sorted((ROOT / "analysis/sql").glob("q*.sql")):
    df = con.execute(f.read_text()).df()
    out[f.stem] = json.loads(df.head(10).to_json(orient="records", date_format="iso"))
    print(f"\n== {f.stem}\n{df.head(10).to_string()}")
(ROOT / "analysis/question_results.json").write_text(json.dumps(out, indent=2))
