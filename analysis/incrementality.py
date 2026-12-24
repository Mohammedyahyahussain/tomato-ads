"""M3 Incrementality of Boost from the staggered rollout (difference-in-differences).

Design
  * Early cities (Bengaluru, Hyderabad, Pune, Chennai) got Boost on 1 Jun (week 9).
  * Late cities (Mumbai, Delhi, Kolkata, Ahmedabad, Jaipur) got it on 27 Jul (week 17).
  * Clean comparison window = weeks 1-16: before week 9 nobody has Boost, weeks 9-16 only early cities do.

Main estimate (restaurant level, "eventual adopters"): restaurants that bought Boost in early cities vs
restaurants that later bought Boost in late cities. Both groups chose to advertise, so self-selection
is held constant. Two-way fixed effects (restaurant + week), SE clustered by restaurant.

Checks
  1. Parallel trends: event study (week-by-week effects relative to week 8). Pre-period effects ~ 0.
  2. Placebo: fake launch at week 5 inside the pre-period -> should be ~ 0.
  3. Spillover / cannibalisation: same DiD on NON-advertisers. If ads only stole orders from rivals,
     non-advertisers in early cities would fall.
  4. Market level: city-week orders (9 cities) with randomisation inference over all 126 ways to pick
     4 "treated" cities out of 9 (honest p-value with few clusters).
  5. Replication on the late rollout (weeks 17-26), using early-city advertisers as the comparison.
  6. Rain/festival control (monsoon starts in June).
Outputs: analysis/output/incrementality.json and figures in analysis/output/.
"""
import itertools, json, pathlib
import duckdb, numpy as np, pandas as pd
import statsmodels.formula.api as smf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis/output"; OUT.mkdir(parents=True, exist_ok=True)
con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)

panel = con.execute("""
    select p.*, w.rain_mm, w.festival_days
    from agg_restaurant_week p
    join (select city, week_num, sum(rain_mm) rain_mm, sum(is_festival::int) festival_days
          from agg_city_day group by 1, 2) w using (city, week_num)""").df()
panel["treated"] = (panel.rollout_cohort == "early").astype(int)

def did(df, y, post_from=9, covars=""):
    d = df.copy(); d["post"] = (d.week_num >= post_from).astype(int); d["tp"] = d.treated * d.post
    m = smf.ols(f"{y} ~ tp {covars} + C(restaurant_id) + C(week_num)", d).fit(
        cov_type="cluster", cov_kwds={"groups": d.restaurant_id})
    lo, hi = m.conf_int().loc["tp"]
    return {"att": float(m.params["tp"]), "se": float(m.bse["tp"]), "ci95": [float(lo), float(hi)],
            "p_value": float(m.pvalues["tp"]), "n_obs": int(m.nobs)}

res = {}
win = panel[panel.week_num <= 16]
adv, nonadv = win[win.is_advertiser], win[~win.is_advertiser]

# ---- main estimates
res["advertisers_orders"] = did(adv, "delivered_orders")
res["advertisers_gmv"] = did(adv, "gmv_inr")
res["advertisers_orders_rain_ctrl"] = did(adv, "delivered_orders", covars="+ rain_mm + festival_days")
res["nonadvertisers_orders"] = did(nonadv, "delivered_orders")
res["nonadvertisers_gmv"] = did(nonadv, "gmv_inr")
res["placebo_week5_orders"] = did(adv[adv.week_num <= 8], "delivered_orders", post_from=5)

base = adv[(adv.treated == 1) & (adv.week_num < 9)]
res["baseline_orders_per_rest_week"] = float(base.delivered_orders.mean())
res["baseline_gmv_per_rest_week"] = float(base.gmv_inr.mean())

# ---- translate into incremental orders / GMV / ROAS for early advertisers, weeks 9-16
tw = adv[(adv.treated == 1) & (adv.week_num >= 9)]
n_rw = len(tw)
spend, attr_orders, attr_gmv = tw.spend_inr.sum(), tw.attributed_orders.sum(), tw.attributed_gmv_inr.sum()
o, g = res["advertisers_orders"], res["advertisers_gmv"]
res["window_summary"] = {
    "treated_restaurant_weeks": int(n_rw), "treated_restaurants": int(tw.restaurant_id.nunique()),
    "spend_inr": float(spend), "attributed_orders": int(attr_orders), "attributed_gmv_inr": float(attr_gmv),
    "naive_roas": float(attr_gmv / spend),
    "incremental_orders": float(o["att"] * n_rw), "incremental_orders_ci95": [float(x * n_rw) for x in o["ci95"]],
    "incremental_gmv_inr": float(g["att"] * n_rw), "incremental_gmv_ci95": [float(x * n_rw) for x in g["ci95"]],
    "incremental_roas": float(g["att"] * n_rw / spend), "incremental_roas_ci95": [float(x * n_rw / spend) for x in g["ci95"]],
    "share_of_attributed_orders_that_are_incremental": float(o["att"] * n_rw / attr_orders),
    "lift_pct": float(o["att"] / res["baseline_orders_per_rest_week"]),
}

# ---- event study (parallel trends) for advertisers, ref week 8
def event_study(df, y, ref=8, weeks=range(1, 17)):
    d = df.copy()
    terms = []
    for k in weeks:
        if k == ref: continue
        d[f"w{k}"] = ((d.week_num == k) & (d.treated == 1)).astype(int); terms.append(f"w{k}")
    m = smf.ols(f"{y} ~ {' + '.join(terms)} + C(restaurant_id) + C(week_num)", d).fit(
        cov_type="cluster", cov_kwds={"groups": d.restaurant_id})
    rows = []
    for k in weeks:
        if k == ref: rows.append((k, 0.0, 0.0, 0.0)); continue
        lo, hi = m.conf_int().loc[f"w{k}"]; rows.append((k, m.params[f"w{k}"], lo, hi))
    es = pd.DataFrame(rows, columns=["week", "effect", "lo", "hi"])
    pre = [f"w{k}" for k in weeks if k < ref]
    ftest = m.f_test(" = 0, ".join(pre) + " = 0")
    return es, float(ftest.pvalue)

es, p_pre = event_study(adv, "delivered_orders")
res["event_study"] = es.to_dict(orient="records"); res["pretrend_joint_f_test_p"] = p_pre

fig, ax = plt.subplots(figsize=(7, 3.4))
ax.axhline(0, color="#999", lw=1); ax.axvline(8.5, color="#c0392b", ls="--", lw=1)
ax.fill_between(es.week, es.lo, es.hi, color="#2e86de", alpha=.18)
ax.plot(es.week, es.effect, "o-", color="#2e86de", ms=4)
ax.set_xlabel("Week (Boost launched in early cities at week 9)"); ax.set_ylabel("Extra orders / restaurant / week")
ax.set_title(f"Event study: early vs late advertisers (pre-trend p = {p_pre:.2f})", fontsize=10)
ax.text(8.6, ax.get_ylim()[1] * .85, "launch", color="#c0392b", fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "event_study.png", dpi=160); plt.close(fig)

# raw trends figure
t = adv.groupby(["week_num", "treated"]).delivered_orders.mean().unstack()
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.plot(t.index, t[1], "o-", ms=3, label="Early-city advertisers (Boost from wk 9)", color="#2e86de")
ax.plot(t.index, t[0], "o-", ms=3, label="Late-city advertisers (Boost from wk 17)", color="#e67e22")
ax.axvline(8.5, color="#c0392b", ls="--", lw=1); ax.legend(fontsize=8, frameon=False)
ax.set_xlabel("Week"); ax.set_ylabel("Delivered orders / restaurant / week")
fig.tight_layout(); fig.savefig(OUT / "raw_trends.png", dpi=160); plt.close(fig)

# ---- market level with randomisation inference (126 permutations)
c = con.execute("""select city, rollout_cohort, week_num, sum(delivered_orders) o, sum(gmv_inr) g
                   from agg_city_day where week_num <= 16 group by all""").df()
c["lo"] = np.log(c.o); c["post"] = (c.week_num >= 9).astype(int)
def city_did(treated_set):
    d = c.copy(); d["tp"] = d.city.isin(treated_set).astype(int) * d.post
    return smf.ols("lo ~ tp + C(city) + C(week_num)", d).fit().params["tp"]
early = ["Bengaluru", "Hyderabad", "Pune", "Chennai"]
actual = city_did(early)
perms = [city_did(s) for s in itertools.combinations(sorted(c.city.unique()), 4)]
res["market_level"] = {"att_log_orders": float(actual), "pct_effect": float(np.exp(actual) - 1),
                       "ri_p_value": float(np.mean(np.abs(perms) >= abs(actual) - 1e-12)), "n_permutations": len(perms)}

# ---- replication on the late rollout (weeks 9-26; early advertisers already treated = comparison)
late = panel[(panel.is_advertiser) & (panel.week_num >= 9)].copy()
late["treated"] = (late.rollout_cohort == "late").astype(int)
res["late_rollout_orders"] = did(late, "delivered_orders", post_from=17)
res["late_rollout_gmv"] = did(late, "gmv_inr", post_from=17)
lt = late[(late.treated == 1) & (late.week_num >= 17)]
res["late_window_summary"] = {
    "spend_inr": float(lt.spend_inr.sum()), "attributed_gmv_inr": float(lt.attributed_gmv_inr.sum()),
    "naive_roas": float(lt.attributed_gmv_inr.sum() / lt.spend_inr.sum()),
    "incremental_roas": float(res["late_rollout_gmv"]["att"] * len(lt) / lt.spend_inr.sum()),
    "incremental_roas_ci95": [float(x * len(lt) / lt.spend_inr.sum()) for x in res["late_rollout_gmv"]["ci95"]],
    "lift_pct": float(res["late_rollout_orders"]["att"] / late[(late.treated == 1) & (late.week_num < 17)].delivered_orders.mean()),
}

# ---- naive vs incremental chart
ws = res["window_summary"]
fig, ax = plt.subplots(figsize=(5.2, 3))
vals = [ws["naive_roas"], ws["incremental_roas"]]
ax.bar(["Naive ROAS\n(24h last-click)", "Incremental ROAS\n(DiD)"], vals, color=["#95a5a6", "#2e86de"], width=.55)
lo, hi = ws["incremental_roas_ci95"]
ax.errorbar([1], [vals[1]], yerr=[[vals[1] - lo], [hi - vals[1]]], color="k", capsize=5)
ax.axhline(1, color="#c0392b", ls="--", lw=1); ax.text(1.32, 1.04, "break-even", color="#c0392b", fontsize=8)
for i, v in enumerate(vals): ax.text(i, v + .08, f"{v:.2f}x", ha="center", fontsize=10, weight="bold")
ax.set_ylabel("GMV per Rs 1 of ad spend"); ax.set_ylim(0, max(vals) + .6)
fig.tight_layout(); fig.savefig(OUT / "naive_vs_incremental.png", dpi=160); plt.close(fig)

(OUT / "incrementality.json").write_text(json.dumps(res, indent=2, default=float))
print(json.dumps({k: v for k, v in res.items() if k != "event_study"}, indent=2, default=float))
