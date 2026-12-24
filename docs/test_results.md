# Model test results

| model | column | test | failing rows | result |
|---|---|---|---|---|
| stg_orders | order_id | unique | 0 | PASS |
| stg_orders | order_id | not_null | 0 | PASS |
| dim_date | date | unique | 0 | PASS |
| dim_date | date | not_null | 0 | PASS |
| dim_date | week_num | not_null | 0 | PASS |
| dim_date | week_num | accepted_range | 0 | PASS |
| dim_city | city | unique | 0 | PASS |
| dim_city | city | not_null | 0 | PASS |
| dim_city | rollout_cohort | accepted_values | 0 | PASS |
| dim_restaurant | restaurant_id | unique | 0 | PASS |
| dim_restaurant | restaurant_id | not_null | 0 | PASS |
| dim_restaurant | city | not_null | 0 | PASS |
| dim_restaurant | city | relationships | 0 | PASS |
| dim_campaign | campaign_id | unique | 0 | PASS |
| dim_campaign | campaign_id | not_null | 0 | PASS |
| dim_campaign | restaurant_id | not_null | 0 | PASS |
| dim_campaign | restaurant_id | relationships | 0 | PASS |
| fct_orders | order_id | unique | 0 | PASS |
| fct_orders | order_id | not_null | 0 | PASS |
| fct_orders | restaurant_id | not_null | 0 | PASS |
| fct_orders | restaurant_id | relationships | 0 | PASS |
| fct_orders | city | not_null | 0 | PASS |
| fct_orders | city | relationships | 0 | PASS |
| fct_orders | order_date | not_null | 0 | PASS |
| fct_orders | order_date | relationships | 0 | PASS |
| fct_orders | status | accepted_values | 0 | PASS |
| fct_orders | gmv_inr | not_null | 0 | PASS |
| fct_orders | gmv_inr | accepted_range | 0 | PASS |
| fct_orders | attributed_click_id | relationships | 0 | PASS |
| fct_ad_clicks | click_id | unique | 0 | PASS |
| fct_ad_clicks | click_id | not_null | 0 | PASS |
| fct_ad_clicks | campaign_id | not_null | 0 | PASS |
| fct_ad_clicks | campaign_id | relationships | 0 | PASS |
| fct_ad_clicks | cost_inr | not_null | 0 | PASS |
| fct_ad_clicks | cost_inr | accepted_range | 0 | PASS |
| fct_ad_impressions | campaign_id | not_null | 0 | PASS |
| fct_ad_impressions | campaign_id | relationships | 0 | PASS |
| fct_ad_impressions | campaign_id, date | unique_combination | 0 | PASS |
| fct_ad_impressions | viewable_impressions <= impressions | expression | 0 | PASS |
| fct_sessions | city, date, platform, app_version | unique_combination | 0 | PASS |
| agg_city_day | city, date | unique_combination | 0 | PASS |
| agg_city_day | delivered_orders <= order_attempts | expression | 0 | PASS |
| agg_restaurant_week | restaurant_id, week_num | unique_combination | 0 | PASS |

43 tests, 0 failed.
