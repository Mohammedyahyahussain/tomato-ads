-- One row per order attempt (deduplicated). GMV = items value of delivered orders.
-- Attribution (sales' rule, reproduced 3.1x): last valid Boost click by the same customer on the
-- same restaurant in the 24 hours before the order.
with last_click as (
    select o.order_id,
           arg_max(c.click_id, c.click_ts)    as attributed_click_id,
           arg_max(c.campaign_id, c.click_ts) as attributed_campaign_id
    from {{ ref('stg_orders') }} o
    join {{ ref('stg_ad_clicks') }} c
      on c.is_valid
     and c.customer_id = o.customer_id
     and c.restaurant_id = o.restaurant_id
     and c.click_ts <= o.order_ts
     and c.click_ts >  o.order_ts - interval 24 hour
    group by 1
)
select
    o.order_id, o.restaurant_id, o.customer_id, o.city, r.cuisine,
    o.order_ts, o.order_date, d.week_num, o.platform, o.app_version, o.payment_method,
    o.items_value_inr, o.delivery_fee_inr, o.discount_inr, o.status,
    (o.status = 'delivered')                                   as is_delivered,
    case when o.status = 'delivered' then o.items_value_inr else 0 end as gmv_inr,
    (lc.order_id is not null)                                  as is_attributed,
    lc.attributed_click_id,
    lc.attributed_campaign_id,
    ac.objective                                               as attributed_objective,
    (o.order_date >= c.boost_launch_date)                      as is_post_launch
from {{ ref('stg_orders') }} o
join {{ ref('stg_restaurants') }} r using (restaurant_id)
join {{ ref('dim_city') }} c on c.city = o.city
join {{ ref('dim_date') }} d on d.date = o.order_date
left join last_click lc using (order_id)
left join {{ ref('stg_campaigns') }} ac on ac.campaign_id = lc.attributed_campaign_id
