-- Restaurant x week panel (every restaurant, every week), used for the incrementality DiD.
with grid as (
    select r.restaurant_id, d.week_num, min(d.date) as week_start
    from {{ ref('dim_restaurant') }} r cross join {{ ref('dim_date') }} d
    group by 1, 2
),
o as (
    select restaurant_id, week_num,
           count(*) filter (where is_delivered) as delivered_orders,
           sum(gmv_inr) as gmv_inr,
           count(*) filter (where is_delivered and is_attributed) as attributed_orders,
           sum(gmv_inr) filter (where is_attributed) as attributed_gmv_inr
    from {{ ref('fct_orders') }} group by 1, 2
),
c as (
    select restaurant_id, week_num, count(*) as clicks, sum(cost_inr) as spend_inr
    from {{ ref('fct_ad_clicks') }} group by 1, 2
)
select g.restaurant_id, r.city, r.cuisine, r.rollout_cohort, r.is_advertiser, g.week_num, g.week_start,
       coalesce(o.delivered_orders, 0) as delivered_orders,
       coalesce(o.gmv_inr, 0) as gmv_inr,
       coalesce(o.attributed_orders, 0) as attributed_orders,
       coalesce(o.attributed_gmv_inr, 0) as attributed_gmv_inr,
       coalesce(c.clicks, 0) as clicks,
       coalesce(c.spend_inr, 0) as spend_inr
from grid g
join {{ ref('dim_restaurant') }} r using (restaurant_id)
left join o using (restaurant_id, week_num)
left join c using (restaurant_id, week_num)
