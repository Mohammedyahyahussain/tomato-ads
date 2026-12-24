select
    r.restaurant_id,
    r.name,
    r.city,
    r.cuisine,
    r.rating,
    r.avg_item_price,
    r.onboarded_at,
    c.rollout_cohort,
    c.boost_launch_date,
    (cp.restaurant_id is not null)        as is_advertiser,
    cp.first_campaign_start
from {{ ref('stg_restaurants') }} r
join {{ ref('dim_city') }} c using (city)
left join (select restaurant_id, min(start_date) as first_campaign_start
           from {{ ref('stg_campaigns') }} group by 1) cp using (restaurant_id)
