-- One row per Boost click. Flags clicks that fall outside their campaign's start/end dates
-- (368 clicks, Rs 3,561, mostly before the 1 June launch = pre-launch test traffic).
select
    c.click_id,
    c.campaign_id,
    c.restaurant_id,
    c.customer_id,
    c.click_ts,
    cast(c.click_ts as date)                         as click_date,
    c.cost_inr,
    c.platform,
    cast(c.click_ts as date) between m.start_date and m.end_date as is_valid
from read_parquet('{{ source('ad_clicks') }}') c
left join read_parquet('{{ source('campaigns') }}') m using (campaign_id)
