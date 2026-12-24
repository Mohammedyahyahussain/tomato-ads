"""Convert the raw CSVs from the dataset zip into data/parquet (compressed, ~20 MB, committed to the repo).
    1. Download the zip from the brief and unzip the CSVs into data/raw/
    2. python scripts/load_raw.py
    3. python build.py
"""
import math, pathlib, duckdb
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect()
PARTS = {"orders": 5, "ad_clicks": 3}   # split big tables so every file stays under ~3 MB
for t in ["orders", "ad_clicks", "ad_impressions", "campaigns", "restaurants", "sessions", "calendar"]:
    src = ROOT / "data/raw" / f"{t}.csv"
    if t in PARTS:
        d = ROOT / "data/parquet" / t; d.mkdir(parents=True, exist_ok=True)
        con.execute(f"create or replace table x as select *, row_number() over () - 1 rn from read_csv_auto('{src}', header=true)")
        n = con.execute("select count(*) from x").fetchone()[0]; per = math.ceil(n / PARTS[t])
        for i in range(PARTS[t]):
            con.execute(f"copy (select * exclude rn from x where rn >= {i * per} and rn < {(i + 1) * per}) to '{d / f'part-{i + 1}.parquet'}' (format parquet, compression zstd)")
    else:
        con.execute(f"copy (select * from read_csv_auto('{src}', header=true)) to '{ROOT / 'data/parquet' / (t + '.parquet')}' (format parquet, compression zstd)")
    print("wrote", t)
