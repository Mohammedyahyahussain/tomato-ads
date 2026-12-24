select
    m.campaign_id, m.restaurant_id, r.city, r.cuisine,
    m.start_date, m.end_date, datediff('day', m.start_date, m.end_date) + 1 as days_live,
    m.cpc_bid_inr, m.daily_budget_inr, m.objective
from {{ ref('stg_campaigns') }} m
join {{ ref('stg_restaurants') }} r using (restaurant_id)
