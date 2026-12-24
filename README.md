# Tomato Ads: is restaurant advertising actually incremental?

India AI Open, Round 2 · Data Analyst (Gen AI) · Scale

Tomato sells pay-per-click "Boost" ads to restaurants. Sales says Boost returns **3x** its cost. Restaurants say it only takes orders they'd have got anyway. This project uses 6 months of data (about 1.6M rows, 9 cities) and the **staggered rollout** to find out which is true. It also explains the week-21 GMV dip and ships an **AI analyst** the ads team can use every day.

## Findings

| | |
|---|---|
| **Sales' ROAS** (24h last-click) | **3.11x**. This reproduces the "3x" claim. |
| **Incremental ROAS** (difference-in-differences) | **0.40x** (95% CI 0.09-0.72), early cities · **0.54x** (0.23-0.85), late-city replication |
| **What that means** | Only about 1 in 6 "attributed" orders is truly extra. Rs 100 of Boost buys about Rs 40-55 of extra GMV. |
| **Lift** | +4.4% delivered orders for advertisers (+5.2% in the replication). No loss for non-advertisers. |
| **Week-21 dip** | Kolkata -20.9%. Cause: Android app 7.4.0 broke UPI payments (64% failure rate), 24-29 Aug. About 590 orders and Rs 3.3-4.6 lakh GMV lost. Rain was a coincidence. |

Full write-up: [`docs/Tomato_Ads_Executive_Readout.pdf`](docs/Tomato_Ads_Executive_Readout.pdf), with a 2-page readout, a CFO memo and the 15 answers.

## What's in the repo

| Requirement | Where |
|---|---|
| **M1** Data models + tests + dictionary + metric definitions | `models/` (staging + marts SQL), `models/schema.yml` (43 tests), `build.py`, `docs/data_dictionary.md`, `docs/metric_definitions.md`, `docs/data_quality.md`, `docs/test_results.md` |
| **M2** The 15 questions | `analysis/sql/q01-q15.sql`, answers in `docs/answers.md` |
| **M3** Incrementality | `analysis/incrementality.py`: DiD, event study, placebo, rain control, non-advertiser spillover, randomisation inference, replication |
| **M4** Week-21 root cause | `analysis/root_cause.py`: traffic x conversion x AOV decomposition, app-version drill-down, sizing, rain check |
| **M5** Dashboards | `/ads` (ads team) and `/restaurant` (restaurant-facing) in `app/` |
| **M6** AI analyst | `app/agent.py` + `semantic/metrics.yml`; `POST /api/ask`; accuracy test `eval/` (20/20); design in `docs/ai_analyst.md` |
| **M7** Executive readout | `docs/Tomato_Ads_Executive_Readout.pdf` (`/report` on the live site) |
| **Bonus** | Anomaly alerts (back-tested: flags Kolkata on day 1) and where-to-move-spend segment analysis: `analysis/segments_and_alerts.py`, `/api/alerts` |

## Run it locally

```bash
pip install -r requirements-analysis.txt
python build.py                      # builds warehouse.duckdb from data/parquet + runs the 43 tests
uvicorn app.main:app --port 8000     # http://localhost:8000
bash scripts/rebuild_all.sh          # rerun every analysis, the docs, the PDF and the eval
```

The raw CSVs are not in the repo (too big). `data/parquet/` holds the same data compressed. To rebuild it from the original zip: unzip into `data/raw/` and run `python scripts/load_raw.py`.

## Stack

DuckDB (warehouse), SQL models with dbt-style tests, Python (pandas, statsmodels) for the causal analysis, FastAPI + Plotly for the dashboards and API, a YAML semantic layer with an optional Gemini fallback for the AI analyst, and Docker on Render.

## Key decisions

See `docs/metric_definitions.md`. In short: delivered orders only; GMV = items value before discount; 24h last-click attribution (it reproduces sales' 3.1x); CTR on impressions served; week 1 = 6-12 Apr 2026, so week 21 = 24-30 Aug.
