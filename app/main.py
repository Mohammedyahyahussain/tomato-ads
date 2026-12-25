"""Tomato Ads web app: dashboards + AI analyst.

Routes
  GET  /                 home
  GET  /ads              ads-team dashboard
  GET  /restaurant       restaurant-facing view
  GET  /analyst          AI analyst chat
  GET  /report           executive readout (PDF)
  POST /api/ask          automated test hook: {"question"} -> {"answer", "value", "sql"}
  POST /api/chat         same + rows + chart (used by the chat page)
  GET  /api/dash/...     JSON for the dashboards
"""
import json, pathlib

import duckdb
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

from app.agent import ask, con, CAUSAL, ROOTCAUSE

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "app/static"
app = FastAPI(title="Tomato Ads analyst", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
db = con()  # one shared read-only connection

def q(sql, params=None):
    return json.loads(db.cursor().execute(sql, params or []).df().to_json(orient="records", date_format="iso"))

class Ask(BaseModel):
    question: str = ""

@app.post("/api/ask")
def api_ask(body: Ask):
    return JSONResponse(ask(body.question).api())

@app.post("/api/chat")
def api_chat(body: Ask):
    return JSONResponse(ask(body.question).chat())

@app.get("/api/ask")
def api_ask_get(question: str = ""):
    return JSONResponse(ask(question).api())

@app.api_route("/health", methods=["GET", "HEAD"])  # HEAD too: uptime monitors check with HEAD
def health():
    return {"ok": True}

# ------------------------------------------------------------------ dashboard data
CITIES = {"Bengaluru", "Hyderabad", "Pune", "Chennai", "Mumbai", "Delhi", "Kolkata", "Ahmedabad", "Jaipur"}

@app.get("/api/dash/ads")
def dash_ads(city: str = "All", week_from: int = 1, week_to: int = 26):
    # city is checked against a fixed list, weeks are ints -> safe to inline
    cf = f" and city = '{city}'" if city in CITIES else ""
    wf = f" and week_num between {max(1, int(week_from))} and {min(26, int(week_to))}"
    k = q(f"""select
        (select sum(cost_inr) from fct_ad_clicks where true{cf}{wf}) spend,
        (select count(*) from fct_ad_clicks where true{cf}{wf}) clicks,
        (select sum(impressions) from fct_ad_impressions where true{cf}{wf}) impressions,
        (select avg(led_to_order_24h::int) from fct_ad_clicks where true{cf}{wf}) cvr,
        (select sum(gmv_inr) filter (where is_attributed) from fct_orders where true{cf}{wf}) attributed_gmv,
        (select count(distinct restaurant_id) from fct_ad_clicks where true{cf}{wf}) advertisers,
        (select sum(gmv_inr) from fct_orders where true{cf}{wf}) gmv""")[0]
    k["ctr"] = (k["clicks"] or 0) / k["impressions"] if k["impressions"] else None
    k["naive_roas"] = (k["attributed_gmv"] or 0) / k["spend"] if k["spend"] else None
    ws, lw = CAUSAL["window_summary"], CAUSAL["late_window_summary"]
    k["incremental_roas"] = ws["incremental_roas"]; k["incremental_roas_ci"] = ws["incremental_roas_ci95"]
    k["incremental_roas_late"] = lw["incremental_roas"]
    weekly = q(f"""with c as (select week_num, sum(cost_inr) spend, count(*) clicks from fct_ad_clicks where true{cf}{wf} group by 1),
                        o as (select week_num, sum(gmv_inr) filter (where is_attributed) attributed_gmv, sum(gmv_inr) gmv from fct_orders where true{cf}{wf} group by 1)
                   select week_num, coalesce(spend,0) spend, coalesce(clicks,0) clicks, coalesce(attributed_gmv,0) attributed_gmv, gmv
                   from o left join c using (week_num) order by 1""")
    by_city = q(f"""with c as (select city, sum(cost_inr) spend, count(*) clicks, avg(led_to_order_24h::int) cvr from fct_ad_clicks where true{wf} group by 1),
                         i as (select city, sum(impressions) imp from fct_ad_impressions where true{wf} group by 1),
                         o as (select city, sum(gmv_inr) filter (where is_attributed) ag from fct_orders where true{wf} group by 1)
                    select c.city, spend, clicks, clicks*1.0/imp ctr, cvr, ag/spend naive_roas, dc.rollout_cohort
                    from c join i using (city) join o using (city) join dim_city dc using (city) order by spend desc""")
    by_cuisine = q(f"""with c as (select cuisine, sum(cost_inr) spend, count(*) clicks, avg(led_to_order_24h::int) cvr from fct_ad_clicks where true{cf}{wf} group by 1),
                            o as (select cuisine, sum(gmv_inr) filter (where is_attributed) ag from fct_orders where true{cf}{wf} group by 1)
                       select cuisine, spend, clicks, cvr, ag/spend naive_roas from c join o using (cuisine) order by naive_roas desc""")
    campaigns = q(f"""with c as (select campaign_id, sum(cost_inr) spend, count(*) clicks, avg(led_to_order_24h::int) cvr, count(distinct click_date) n_days
                                 from fct_ad_clicks where true{cf}{wf} group by 1),
                           o as (select attributed_campaign_id campaign_id, sum(gmv_inr) ag from fct_orders where is_attributed{cf}{wf} group by 1)
                      select d.campaign_id, d.restaurant_id, d.city, d.cuisine, d.objective, d.cpc_bid_inr, d.daily_budget_inr,
                             c.spend, c.clicks, c.cvr, o.ag / c.spend naive_roas, c.spend / (d.daily_budget_inr * c.n_days) budget_used
                      from c join dim_campaign d using (campaign_id) left join o using (campaign_id)
                      order by c.spend desc limit 25""")
    return {"kpis": k, "weekly": weekly, "by_city": by_city, "by_cuisine": by_cuisine, "campaigns": campaigns,
            "event_study": CAUSAL["event_study"], "pretrend_p": CAUSAL["pretrend_joint_f_test_p"],
            "causal": {"early": ws, "late": lw, "nonadvertisers": CAUSAL["nonadvertisers_orders"], "market": CAUSAL["market_level"]}}

@app.get("/api/dash/overview")
def dash_overview():
    weekly = q("select city, week_num, sum(gmv_inr) gmv, sum(sessions) sessions, sum(delivered_orders) orders from agg_city_day group by 1, 2 order by 1, 2")
    return {"weekly": weekly, "root_cause": ROOTCAUSE}

@app.get("/api/alerts")
def alerts():
    """Back-tested anomaly alerts (analysis/segments_and_alerts.py) + where-to-move-spend segments."""
    return json.loads((ROOT / "analysis/output/segments_alerts.json").read_text())

@app.get("/api/restaurants")
def restaurants():
    return q("""select restaurant_id, name, city, cuisine from dim_restaurant where is_advertiser order by city, restaurant_id""")

@app.get("/api/dash/restaurant")
def dash_restaurant(restaurant_id: str = Query(...)):
    info = q("select * from dim_restaurant where restaurant_id = ?", [restaurant_id])
    if not info:
        return JSONResponse({"error": "unknown restaurant"}, status_code=404)
    k = q("""select (select sum(cost_inr) from fct_ad_clicks where restaurant_id = ?) spend,
                    (select count(*) from fct_ad_clicks where restaurant_id = ?) clicks,
                    (select sum(impressions) from fct_ad_impressions where restaurant_id = ?) impressions,
                    (select count(*) filter (where is_attributed and is_delivered) from fct_orders where restaurant_id = ?) attributed_orders,
                    (select sum(gmv_inr) filter (where is_attributed) from fct_orders where restaurant_id = ?) attributed_gmv,
                    (select count(*) filter (where is_delivered) from fct_orders where restaurant_id = ?) orders,
                    (select sum(gmv_inr) from fct_orders where restaurant_id = ?) gmv""", [restaurant_id] * 7)[0]
    ws, lw = CAUSAL["window_summary"], CAUSAL["late_window_summary"]
    inc_ratio = (ws["incremental_gmv_inr"] + lw["incremental_roas"] * lw["spend_inr"]) / (ws["attributed_gmv_inr"] + lw["attributed_gmv_inr"])
    k["incremental_share"] = inc_ratio
    k["est_incremental_gmv"] = (k["attributed_gmv"] or 0) * inc_ratio
    k["naive_roas"] = (k["attributed_gmv"] or 0) / k["spend"] if k["spend"] else None
    k["est_incremental_roas"] = k["est_incremental_gmv"] / k["spend"] if k["spend"] else None
    k["ctr"] = k["clicks"] / k["impressions"] if k["impressions"] else None
    weekly = q("""select week_num, delivered_orders, attributed_orders, gmv_inr, attributed_gmv_inr, spend_inr, clicks
                  from agg_restaurant_week where restaurant_id = ? order by week_num""", [restaurant_id])
    campaigns = q("select * from dim_campaign where restaurant_id = ? order by start_date", [restaurant_id])
    peers = q("""select avg(spend) spend from (select restaurant_id, sum(cost_inr) spend from fct_ad_clicks
                 where city = ? group by 1)""", [info[0]["city"]])[0]
    return {"info": info[0], "kpis": k, "weekly": weekly, "campaigns": campaigns, "city_avg_spend": peers["spend"]}

# ------------------------------------------------------------------ pages
def page(name):
    return HTMLResponse((STATIC / name).read_text())

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def home(): return page("index.html")

@app.get("/ads", response_class=HTMLResponse)
def ads(): return page("ads.html")

@app.get("/restaurant", response_class=HTMLResponse)
def restaurant(): return page("restaurant.html")

@app.get("/analyst", response_class=HTMLResponse)
def analyst(): return page("analyst.html")

def _plotly_path():
    """Plotly's JS ships inside the plotly Python package, so we serve it from there (no 4.7 MB file in the repo)."""
    local = STATIC / "plotly.min.js"
    if local.exists():
        return local
    import plotly
    return pathlib.Path(plotly.__file__).parent / "package_data" / "plotly.min.js"

@app.get("/plotly.min.js")
def plotly_js(): return FileResponse(_plotly_path(), media_type="application/javascript", headers={"Cache-Control": "public, max-age=86400"})

@app.get("/style.css")
def css(): return FileResponse(STATIC / "style.css", media_type="text/css")

@app.get("/report")
@app.get("/report.pdf")
def report():
    return FileResponse(ROOT / "docs/Tomato_Ads_Executive_Readout.pdf", media_type="application/pdf",
                        headers={"Content-Disposition": "inline; filename=Tomato_Ads_Executive_Readout.pdf"})

@app.get("/figures/{name}")
def figure(name: str):
    p = (ROOT / "analysis/output" / name).resolve()
    if p.parent != (ROOT / "analysis/output").resolve() or p.suffix != ".png" or not p.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(p, media_type="image/png")
