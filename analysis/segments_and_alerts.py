"""Bonus: (1) where to move Boost spend (incrementality by segment) and (2) anomaly alerts.

(1) Same DiD as incrementality.py (early vs late advertisers, weeks 1-16), run separately per segment.
    Segment results are noisy (few restaurants each) -> use them to steer targeting, not as exact numbers.
(2) Daily anomaly alerts per city: GMV and payment-failure rate vs the trailing 28 days (robust z-score
    using median / MAD). Also payment-failure rate per app version. Back-tested: catches the Kolkata 7.4.0
    incident on day 1 (24 Aug).
Also: attribution-lag profile (how long after the click the "attributed" order happens).
"""
import json, pathlib
import duckdb, numpy as np, pandas as pd
import statsmodels.formula.api as smf

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis/output"
con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)
res = {}

p = con.execute("""select a.*, r.rating, r.avg_item_price, c.objective
    from agg_restaurant_week a join dim_restaurant r using (restaurant_id)
    left join (select restaurant_id, any_value(objective) objective from dim_campaign group by 1) c using (restaurant_id)
    where a.week_num <= 16 and a.is_advertiser""").df()
p["treated"] = (p.rollout_cohort == "early").astype(int); p["tp"] = p.treated * (p.week_num >= 9).astype(int)
p["rating_band"] = pd.cut(p.rating, [0, 3.8, 4.2, 5], labels=["3.8 or below", "3.9-4.2", "above 4.2"]).astype(str)
seg = []
for col in ["rating_band", "objective", "cuisine"]:
    for v, d in p.groupby(col):
        if d.treated.nunique() < 2: continue
        mg = smf.ols("gmv_inr ~ tp + C(restaurant_id) + C(week_num)", d).fit(cov_type="cluster", cov_kwds={"groups": d.restaurant_id})
        sp = d[(d.treated == 1) & (d.week_num >= 9)]
        s = sp.spend_inr.sum(); lo, hi = mg.conf_int().loc["tp"]
        seg.append({"segment": col, "value": v, "restaurants": int(d.restaurant_id.nunique()),
                    "naive_roas": float(sp.attributed_gmv_inr.sum() / s), "incremental_roas": float(mg.params.tp * len(sp) / s),
                    "ci95": [float(lo * len(sp) / s), float(hi * len(sp) / s)]})
res["segments"] = seg

lag = con.execute("""select case when lag_h < 1 then '0-1h' when lag_h < 6 then '1-6h' when lag_h < 12 then '6-12h' when lag_h < 18 then '12-18h' else '18-24h' end bucket,
                            count(*) n
                     from (select epoch(o.order_ts - c.click_ts) / 3600 lag_h from fct_orders o join fct_ad_clicks c on c.click_id = o.attributed_click_id where o.is_delivered)
                     group by 1 order by 1""").df()
lag["share"] = lag.n / lag.n.sum(); res["attribution_lag"] = lag.to_dict(orient="records")

# ---- anomaly alerts
d = con.execute("select city, date, gmv_inr, order_attempts, payment_failed from agg_city_day order by city, date").df()
d["pf_rate"] = d.payment_failed / d.order_attempts
alerts = []
for city, g in d.groupby("city"):
    g = g.reset_index(drop=True)
    for metric, direction in [("gmv_inr", -1), ("pf_rate", 1)]:
        med = g[metric].rolling(28, min_periods=21).median().shift(1)
        mad = (g[metric] - med).abs().rolling(28, min_periods=21).median().shift(1) * 1.4826
        z = (g[metric] - med) / mad.replace(0, np.nan)
        for i in np.where(direction * z > 4)[0]:
            alerts.append({"city": city, "date": str(g.date[i])[:10], "metric": "GMV" if metric == "gmv_inr" else "payment failure rate",
                           "value": float(g[metric][i]), "baseline": float(med[i]), "z": float(z[i])})
av = con.execute("""select order_date, city, platform, app_version, count(*) n, avg((status='payment_failed')::int) pf
                    from fct_orders group by all having count(*) >= 30 and avg((status='payment_failed')::int) > 0.10 order by 1""").df()
res["alerts"] = sorted(alerts, key=lambda a: a["date"])
res["app_version_alerts"] = json.loads(av.to_json(orient="records", date_format="iso"))
(OUT / "segments_alerts.json").write_text(json.dumps(res, indent=2, default=float))
print(pd.DataFrame(seg).round(2).to_string())
print(lag.round(3).to_string())
print(pd.DataFrame(res["alerts"]).to_string())
print(av.to_string())
