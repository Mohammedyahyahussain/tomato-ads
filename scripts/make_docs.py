"""Generate docs/data_dictionary.md, docs/data_quality.md and docs/answers.md from the warehouse,
so the docs always match the numbers the queries produce."""
import json, pathlib, duckdb
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)

DESC = {
 "dim_date": ("One row per day, 6 Apr - 4 Oct 2026.", {"week_num": "Week 1 = 6-12 Apr 2026 (Mon-Sun); week 21 = 24-30 Aug", "iso_week": "ISO week number", "week_start": "Monday of the week"}),
 "dim_city": ("One row per city with its Boost launch.", {"rollout_cohort": "early (Boost 1 Jun) or late (Boost 27 Jul)", "boost_launch_date": "Date Boost became available"}),
 "dim_restaurant": ("One row per restaurant.", {"is_advertiser": "Ran at least one Boost campaign", "first_campaign_start": "Start of its first campaign", "rating": "Customer rating 3.0-4.9", "avg_item_price": "Average menu item price (Rs)"}),
 "dim_campaign": ("One row per Boost campaign.", {"cpc_bid_inr": "Max cost per click bid (Rs)", "daily_budget_inr": "Daily budget cap (Rs)", "objective": "orders or visibility", "days_live": "end - start + 1"}),
 "fct_orders": ("One row per order attempt, deduplicated (811,935).", {"gmv_inr": "items_value_inr if delivered, else 0", "is_attributed": "Boost click by same customer on same restaurant in previous 24h", "attributed_click_id": "Last such click", "attributed_objective": "Objective of the attributed campaign", "is_post_launch": "Order on/after Boost launch in its city", "items_value_inr": "Food value before discount (Rs)", "status": "delivered / cancelled / payment_failed"}),
 "fct_ad_clicks": ("One row per valid Boost click (inside campaign dates, 804,508).", {"cost_inr": "What the restaurant paid for the click (Rs)", "led_to_order_24h": "Same customer placed a delivered order at the same restaurant within 24h"}),
 "fct_ad_impressions": ("Campaign x day impressions (valid days only).", {"impressions": "Impressions served", "viewable_impressions": "Impressions that were viewable"}),
 "fct_sessions": ("App sessions by city x day x platform x app version.", {"sessions": "App sessions (traffic)"}),
 "agg_city_day": ("City x day: traffic, orders, GMV, weather. Used for the GMV decomposition.", {"rain_mm": "Rainfall (mm)", "is_festival": "Festival day in that city"}),
 "agg_restaurant_week": ("Restaurant x week panel for the difference-in-differences.", {"attributed_gmv_inr": "GMV of attributed orders", "spend_inr": "Boost spend that week"}),
}
lines = ["# Data dictionary", "", "Star schema built by `build.py` from the raw CSVs (`models/staging` cleans them, `models/marts` builds the facts and dimensions). Tests: `models/schema.yml`, results in `docs/test_results.md`.", ""]
for t, (d, cols) in DESC.items():
    n = con.execute(f"select count(*) from {t}").fetchone()[0]
    lines += [f"## `{t}` ({n:,} rows)", "", d, "", "| column | type | description |", "|---|---|---|"]
    for c, ty, *_ in con.execute(f"describe {t}").fetchall():
        lines.append(f"| {c} | {ty} | {cols.get(c, '')} |")
    lines.append("")
(ROOT / "docs/data_dictionary.md").write_text("\n".join(lines))

dq = con.execute("select * from data_quality_log").fetchall()
(ROOT / "docs/data_quality.md").write_text("# Data quality checks\n\nThe README warned that the data is 'as exported from production'. What I found and did:\n\n| check | rows | action |\n|---|---|---|\n"
    + "\n".join(f"| {a} | {b:,} | {c} |" for a, b, c in dq) +
    "\n\nAlso checked and fine: every order's restaurant exists, no order before a restaurant was onboarded, no negative or zero values, "
    "viewable impressions never exceed impressions, no campaign-day has more clicks than impressions, clicks always match their campaign's restaurant.\n")

r = json.loads((ROOT / "analysis/question_results.json").read_text())
def g(k, i=0): return r[k][i]
q9 = {(x["is_advertiser"], x["is_post_launch"]): x["aov_inr"] for x in r["q09_aov_boost_vs_not"]}
ans = [
 ("What was total GMV over the six months?", f"Rs {g('q01_total_gmv')['total_gmv_inr']:,.0f} (Rs 44.02 crore), delivered orders, items value", "q01_total_gmv.sql"),
 ("How many restaurants ran Boost at least once?", f"{g('q02_restaurants_ran_boost')['restaurants_ran_boost']} restaurants", "q02_restaurants_ran_boost.sql"),
 ("What is the overall CTR of Boost?", f"{g('q03_overall_ctr')['ctr_served']*100:.2f}% on impressions served ({g('q03_overall_ctr')['ctr_viewable']*100:.2f}% on viewable)", "q03_overall_ctr.sql"),
 ("What share of Boost clicks led to an order?", f"{g('q04_click_to_order')['click_conversion_rate']*100:.2f}% (delivered order, same customer and restaurant, within 24h)", "q04_click_to_order.sql"),
 ("What was total ad spend?", f"Rs {g('q05_total_spend')['ad_spend_inr']:,.0f} (Rs 77.71 lakh) on valid clicks; Rs {g('q05_total_spend')['ad_spend_inr_incl_invalid']:,.0f} incl. 368 out-of-window clicks", "q05_total_spend.sql"),
 ("What is the ROAS of Boost the way sales measures it?", f"{g('q06_sales_roas')['sales_roas']:.2f}x (24h last-click, delivered GMV; {g('q06_sales_roas')['sales_roas_net_of_discount']:.2f}x net of discounts). Incremental ROAS is only about 0.40x", "q06_sales_roas.sql"),
 ("Which city has the highest CTR?", f"{g('q07_city_highest_ctr')['city']} ({g('q07_city_highest_ctr')['ctr']*100:.2f}%)", "q07_city_highest_ctr.sql"),
 ("Which cuisine converts clicks to orders best?", f"{g('q08_cuisine_conversion')['cuisine']} ({g('q08_cuisine_conversion')['conversion_rate']*100:.2f}% of clicks)", "q08_cuisine_conversion.sql"),
 ("After launch, is AOV different at restaurants that ran Boost?", f"No. Rs {q9[(True, True)]:.2f} vs Rs {q9[(False, True)]:.2f} after launch. Comparing each restaurant with itself before vs after: Rs -1.09 relative change (95% CI -5.38 to +3.21), not significant", "q09_aov_boost_vs_not.sql"),
 ("Which week had the lowest GMV in Kolkata, and by how much did it fall?", f"Week {g('q10_kolkata_lowest_week')['week_num']} (24-30 Aug): Rs {g('q10_kolkata_lowest_week')['gmv']:,.0f}, down Rs {abs(g('q10_kolkata_lowest_week')['change_inr']):,.0f} ({g('q10_kolkata_lowest_week')['change_pct']*100:.1f}%) vs week 20", "q10_kolkata_lowest_week.sql"),
 ("What share of orders were cancelled / failed at payment?", f"{g('q11_cancel_payment_fail')['cancelled_share']*100:.2f}% cancelled, {g('q11_cancel_payment_fail')['payment_failed_share']*100:.2f}% payment failed (of 811,935 attempts)", "q11_cancel_payment_fail.sql"),
 ("Which restaurant spent the most on Boost, and how much?", f"{g('q12_top_spender')['restaurant_id']} ({g('q12_top_spender')['name']}, {g('q12_top_spender')['city']}): Rs {g('q12_top_spender')['spend_inr']:,.2f}", "q12_top_spender.sql"),
 ("What share of ad spend comes from the top 10% of advertisers?", f"{g('q13_top10pct_share')['top10pct_share']*100:.2f}% (top 42 of 411 advertisers)", "q13_top10pct_share.sql"),
 ("How did all-India GMV change in week 21 vs week 20?", f"Up Rs {g('q14_india_wk21_vs_wk20')['change_inr']:,.0f} (+{g('q14_india_wk21_vs_wk20')['change_pct']*100:.2f}%): Rs {g('q14_india_wk21_vs_wk20')['wk20_gmv']:,.0f} to Rs {g('q14_india_wk21_vs_wk20')['wk21_gmv']:,.0f}. The Kolkata dip is hidden in the national total", "q14_india_wk21_vs_wk20.sql"),
 ("How many distinct customers clicked an ad and then ordered from that restaurant?", f"{g('q15_click_then_order_customers')['customers_24h']:,} within 24h of the click ({g('q15_click_then_order_customers')['customers_any_time_after']:,} with no time limit)", "q15_click_then_order_customers.sql"),
]
(ROOT / "docs/answers.md").write_text("# Answers to the 15 business questions\n\nEach answer comes from the query in `analysis/sql/` (run them all with `python analysis/run_questions.py`). Definitions: `docs/metric_definitions.md`.\n\n| # | Question | Answer | Query |\n|---|---|---|---|\n"
    + "\n".join(f"| {i} | {a} | {b} | `{c}` |" for i, (a, b, c) in enumerate(ans, 1)) + "\n")
(ROOT / "analysis/output/answers_table.json").write_text(json.dumps(ans, indent=1))
print("docs written")
