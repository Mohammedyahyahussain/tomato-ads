# Data dictionary

Star schema built by `build.py` from the raw CSVs (`models/staging` cleans them, `models/marts` builds the facts and dimensions). Tests: `models/schema.yml`, results in `docs/test_results.md`.

## `dim_date` (182 rows)

One row per day, 6 Apr - 4 Oct 2026.

| column | type | description |
|---|---|---|
| date | DATE |  |
| week_num | INTEGER | Week 1 = 6-12 Apr 2026 (Mon-Sun); week 21 = 24-30 Aug |
| week_start | DATE | Monday of the week |
| day_of_week | INTEGER |  |
| iso_week | INTEGER | ISO week number |
| month | VARCHAR |  |
| is_weekend | BOOLEAN |  |

## `dim_city` (9 rows)

One row per city with its Boost launch.

| column | type | description |
|---|---|---|
| city | VARCHAR |  |
| rollout_cohort | VARCHAR | early (Boost 1 Jun) or late (Boost 27 Jul) |
| boost_launch_date | DATE | Date Boost became available |

## `dim_restaurant` (1,080 rows)

One row per restaurant.

| column | type | description |
|---|---|---|
| restaurant_id | VARCHAR |  |
| name | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| rating | DOUBLE | Customer rating 3.0-4.9 |
| avg_item_price | BIGINT | Average menu item price (Rs) |
| onboarded_at | DATE |  |
| rollout_cohort | VARCHAR |  |
| boost_launch_date | DATE |  |
| is_advertiser | BOOLEAN | Ran at least one Boost campaign |
| first_campaign_start | DATE | Start of its first campaign |

## `dim_campaign` (411 rows)

One row per Boost campaign.

| column | type | description |
|---|---|---|
| campaign_id | VARCHAR |  |
| restaurant_id | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| start_date | DATE |  |
| end_date | DATE |  |
| days_live | BIGINT | end - start + 1 |
| cpc_bid_inr | DOUBLE | Max cost per click bid (Rs) |
| daily_budget_inr | BIGINT | Daily budget cap (Rs) |
| objective | VARCHAR | orders or visibility |

## `fct_orders` (811,935 rows)

One row per order attempt, deduplicated (811,935).

| column | type | description |
|---|---|---|
| order_id | VARCHAR |  |
| restaurant_id | VARCHAR |  |
| customer_id | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| order_ts | TIMESTAMP |  |
| order_date | DATE |  |
| week_num | INTEGER |  |
| platform | VARCHAR |  |
| app_version | VARCHAR |  |
| payment_method | VARCHAR |  |
| items_value_inr | DOUBLE | Food value before discount (Rs) |
| delivery_fee_inr | BIGINT |  |
| discount_inr | DOUBLE |  |
| status | VARCHAR | delivered / cancelled / payment_failed |
| is_delivered | BOOLEAN |  |
| gmv_inr | DOUBLE | items_value_inr if delivered, else 0 |
| is_attributed | BOOLEAN | Boost click by same customer on same restaurant in previous 24h |
| attributed_click_id | VARCHAR | Last such click |
| attributed_campaign_id | VARCHAR |  |
| attributed_objective | VARCHAR | Objective of the attributed campaign |
| is_post_launch | BOOLEAN | Order on/after Boost launch in its city |

## `fct_ad_clicks` (804,508 rows)

One row per valid Boost click (inside campaign dates, 804,508).

| column | type | description |
|---|---|---|
| click_id | VARCHAR |  |
| campaign_id | VARCHAR |  |
| restaurant_id | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| customer_id | VARCHAR |  |
| click_ts | TIMESTAMP |  |
| click_date | DATE |  |
| week_num | INTEGER |  |
| cost_inr | DOUBLE | What the restaurant paid for the click (Rs) |
| platform | VARCHAR |  |
| objective | VARCHAR |  |
| led_to_order_24h | BOOLEAN | Same customer placed a delivered order at the same restaurant within 24h |

## `fct_ad_impressions` (30,550 rows)

Campaign x day impressions (valid days only).

| column | type | description |
|---|---|---|
| campaign_id | VARCHAR |  |
| restaurant_id | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| objective | VARCHAR |  |
| date | DATE |  |
| week_num | INTEGER |  |
| impressions | BIGINT | Impressions served |
| viewable_impressions | BIGINT | Impressions that were viewable |

## `fct_sessions` (4,920 rows)

App sessions by city x day x platform x app version.

| column | type | description |
|---|---|---|
| city | VARCHAR |  |
| date | DATE |  |
| week_num | INTEGER |  |
| platform | VARCHAR |  |
| app_version | VARCHAR |  |
| sessions | BIGINT | App sessions (traffic) |

## `agg_city_day` (1,638 rows)

City x day: traffic, orders, GMV, weather. Used for the GMV decomposition.

| column | type | description |
|---|---|---|
| city | VARCHAR |  |
| date | DATE |  |
| week_num | INTEGER |  |
| rollout_cohort | VARCHAR |  |
| sessions | HUGEINT |  |
| order_attempts | BIGINT |  |
| delivered_orders | BIGINT |  |
| gmv_inr | DOUBLE |  |
| payment_failed | BIGINT |  |
| cancelled | BIGINT |  |
| rain_mm | DOUBLE | Rainfall (mm) |
| is_festival | BOOLEAN | Festival day in that city |
| festival_name | VARCHAR |  |

## `agg_restaurant_week` (28,080 rows)

Restaurant x week panel for the difference-in-differences.

| column | type | description |
|---|---|---|
| restaurant_id | VARCHAR |  |
| city | VARCHAR |  |
| cuisine | VARCHAR |  |
| rollout_cohort | VARCHAR |  |
| is_advertiser | BOOLEAN |  |
| week_num | INTEGER |  |
| week_start | DATE |  |
| delivered_orders | BIGINT |  |
| gmv_inr | DOUBLE |  |
| attributed_orders | BIGINT |  |
| attributed_gmv_inr | DOUBLE | GMV of attributed orders |
| clicks | BIGINT |  |
| spend_inr | DOUBLE | Boost spend that week |
