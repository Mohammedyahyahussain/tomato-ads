# Answers to the 15 business questions

Each answer comes from the query in `analysis/sql/` (run them all with `python analysis/run_questions.py`). Definitions: `docs/metric_definitions.md`.

| # | Question | Answer | Query |
|---|---|---|---|
| 1 | What was total GMV over the six months? | Rs 440,228,493 (Rs 44.02 crore), delivered orders, items value | `q01_total_gmv.sql` |
| 2 | How many restaurants ran Boost at least once? | 411 restaurants | `q02_restaurants_ran_boost.sql` |
| 3 | What is the overall CTR of Boost? | 2.29% on impressions served (3.52% on viewable) | `q03_overall_ctr.sql` |
| 4 | What share of Boost clicks led to an order? | 5.23% (delivered order, same customer and restaurant, within 24h) | `q04_click_to_order.sql` |
| 5 | What was total ad spend? | Rs 7,770,833 (Rs 77.71 lakh) on valid clicks; Rs 7,774,394 incl. 368 out-of-window clicks | `q05_total_spend.sql` |
| 6 | What is the ROAS of Boost the way sales measures it? | 3.11x (24h last-click, delivered GMV; 3.01x net of discounts). Incremental ROAS is only about 0.40x | `q06_sales_roas.sql` |
| 7 | Which city has the highest CTR? | Ahmedabad (3.33%) | `q07_city_highest_ctr.sql` |
| 8 | Which cuisine converts clicks to orders best? | Pizza (5.95% of clicks) | `q08_cuisine_conversion.sql` |
| 9 | After launch, is AOV different at restaurants that ran Boost? | No. Rs 573.55 vs Rs 573.92 after launch. Comparing each restaurant with itself before vs after: Rs -1.09 relative change (95% CI -5.38 to +3.21), not significant | `q09_aov_boost_vs_not.sql` |
| 10 | Which week had the lowest GMV in Kolkata, and by how much did it fall? | Week 21 (24-30 Aug): Rs 1,498,844, down Rs 396,176 (-20.9%) vs week 20 | `q10_kolkata_lowest_week.sql` |
| 11 | What share of orders were cancelled / failed at payment? | 3.95% cancelled, 1.59% payment failed (of 811,935 attempts) | `q11_cancel_payment_fail.sql` |
| 12 | Which restaurant spent the most on Boost, and how much? | RCHE093 (Che Street Food Kitchen 93, Chennai): Rs 40,734.36 | `q12_top_spender.sql` |
| 13 | What share of ad spend comes from the top 10% of advertisers? | 19.26% (top 42 of 411 advertisers) | `q13_top10pct_share.sql` |
| 14 | How did all-India GMV change in week 21 vs week 20? | Up Rs 114,736 (+0.67%): Rs 17,249,386 to Rs 17,364,122. The Kolkata dip is hidden in the national total | `q14_india_wk21_vs_wk20.sql` |
| 15 | How many distinct customers clicked an ad and then ordered from that restaurant? | 34,356 within 24h of the click (42,945 with no time limit) | `q15_click_then_order_customers.sql` |
