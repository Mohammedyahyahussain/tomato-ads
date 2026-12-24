-- City x day: traffic, orders, GMV, weather. Used for GMV decomposition and DiD.
with o as (
    select city, order_date as date,
           count(*)                       as order_attempts,
           count(*) filter (where is_delivered) as delivered_orders,
           sum(gmv_inr)                   as gmv_inr,
           count(*) filter (where status = 'payment_failed') as payment_failed,
           count(*) filter (where status = 'cancelled')      as cancelled
    from {{ ref('fct_orders') }} group by 1, 2
),
s as (select city, date, sum(sessions) as sessions from {{ ref('fct_sessions') }} group by 1, 2)
select k.city, k.date, d.week_num, c.rollout_cohort,
       coalesce(s.sessions, 0) as sessions,
       coalesce(o.order_attempts, 0) as order_attempts,
       coalesce(o.delivered_orders, 0) as delivered_orders,
       coalesce(o.gmv_inr, 0) as gmv_inr,
       coalesce(o.payment_failed, 0) as payment_failed,
       coalesce(o.cancelled, 0) as cancelled,
       k.rain_mm, k.is_festival, k.festival_name
from {{ ref('stg_calendar') }} k
join {{ ref('dim_date') }} d using (date)
join {{ ref('dim_city') }} c using (city)
left join o using (city, date)
left join s using (city, date)
