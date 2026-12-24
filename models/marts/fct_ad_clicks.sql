-- Valid Boost clicks only (inside campaign dates). led_to_order_24h = the same customer placed a
-- delivered order at the same restaurant within 24 hours after the click.
with clicks as (
    select * from {{ ref('stg_ad_clicks') }} where is_valid
),
conv as (
    select distinct c.click_id
    from clicks c
    join {{ ref('stg_orders') }} o
      on o.customer_id = c.customer_id
     and o.restaurant_id = c.restaurant_id
     and o.order_ts >= c.click_ts
     and o.order_ts <  c.click_ts + interval 24 hour
     and o.status = 'delivered'
)
select
    c.click_id, c.campaign_id, c.restaurant_id, r.city, r.cuisine, c.customer_id,
    c.click_ts, c.click_date, d.week_num, c.cost_inr, c.platform, m.objective,
    (conv.click_id is not null) as led_to_order_24h
from clicks c
join {{ ref('stg_restaurants') }} r using (restaurant_id)
join {{ ref('stg_campaigns') }} m using (campaign_id)
join {{ ref('dim_date') }} d on d.date = c.click_date
left join conv using (click_id)
