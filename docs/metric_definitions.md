# Metric definitions and the choices behind them

The ads team's spec (v0.3) left four questions open on purpose: **which revenue, which attribution window, which impressions, which orders**. Here is what I chose and why. Every number in the dashboards, the AI analyst and the report uses these definitions, which live in code in `semantic/metrics.yml` and `models/`.

## The four open questions

| Open question | Decision | Why |
|---|---|---|
| **Which orders count?** | **Delivered orders only** for GMV, ROAS and conversion. Cancelled and payment-failed attempts still appear in cancellation and payment-failure rates. | A cancelled or failed order produces no GMV for the restaurant, so counting it would overstate what ads deliver. Duplicate rows (1,200) are removed before anything is counted. |
| **Which revenue?** | **GMV = `items_value_inr` of delivered orders**: food value before discount, excluding the delivery fee. | The delivery fee isn't restaurant revenue, and discounts are a separate lever. Net of discount, sales ROAS is 3.01x instead of 3.11x, so the choice doesn't change any conclusion. Both are reported. |
| **Which attribution window?** | **24-hour last click**: an order is attributed to Boost if the same customer clicked a Boost ad for the same restaurant in the 24 hours before ordering. If there were several clicks, the latest one gets the credit. | This reproduces the sales team's number: 24h gives **3.11x**, which is "3x". 7-day gives 3.76x and 30-day gives 4.10x. I use sales' rule so we argue about incrementality, not definitions. Only **4%** of these orders happen within 1 hour of the click and 75% happen 6+ hours later, which is a sign that most of them are not caused by the click (see the readout). |
| **Which impressions?** | **CTR = clicks / impressions served.** Viewable CTR (clicks / viewable impressions) is also reported. | "Served" is the standard denominator and matches what restaurants are billed against. Overall CTR is 2.29% on served and 3.52% on viewable impressions. |

## Metric dictionary

| Metric | Definition | Value (all data) |
|---|---|---|
| GMV | Sum of `items_value_inr` on delivered orders | Rs 44.02 crore |
| Ad spend | Sum of `cost_inr` on valid Boost clicks (inside the campaign dates) | Rs 77.71 lakh |
| CTR | Valid clicks / impressions served | 2.29% |
| Conversion rate (click) | Share of valid clicks followed by a delivered order from the same customer at the same restaurant within 24h | 5.23% |
| Attributed order | Delivered order with a valid click by the same customer on the same restaurant in the previous 24h (last click wins) | 42,010 orders |
| ROAS (naive / sales) | Attributed GMV / ad spend | **3.11x** |
| Incremental ROAS | GMV that would not have happened without Boost / ad spend. Estimated with difference-in-differences on the staggered rollout (see `analysis/incrementality.py`) | **0.40x** (95% CI 0.09-0.72) early cities; **0.54x** (0.23-0.85) late cities |
| AOV | GMV / delivered orders | Rs 574 |
| Active campaign | A campaign on a date between its `start_date` and `end_date` (inclusive) | 411 campaigns, 411 restaurants |
| Week | Calendar week, Monday to Sunday. `week_num` 1 = 6-12 Apr 2026 (the first week of data), so **week 21 = 24-30 Aug 2026**. The ISO week number is kept as `iso_week` | 26 weeks |
| Session conversion | Delivered orders / app sessions (used in the GMV decomposition) | about 17% |

## Other decisions

- **Clicks and impressions outside their campaign dates** (368 clicks worth Rs 3,561, plus 271 impression rows) are excluded. Most are dated before the 1 June launch, which looks like test traffic. This changes total spend by 0.05%.
- **City spellings** in orders (Bangalore, Bombay, Calcutta, New Delhi; 369 rows) are mapped to the restaurant's city.
- **Orders with no customer_id** (397 after dedup) are kept for GMV but can't be attributed to a click.
- **"Ran Boost"** means a restaurant had a campaign with at least one valid click or impression (411 restaurants; both definitions give the same count).
- **Customers who clicked and then ordered** (Q15): the headline uses the same 24h window (34,356). With no time limit the figure is 42,945.
