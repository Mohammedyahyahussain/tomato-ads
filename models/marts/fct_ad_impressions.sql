select i.campaign_id, i.restaurant_id, r.city, r.cuisine, m.objective, i.date, d.week_num,
       i.impressions, i.viewable_impressions
from {{ ref('stg_ad_impressions') }} i
join {{ ref('stg_restaurants') }} r using (restaurant_id)
join {{ ref('stg_campaigns') }} m using (campaign_id)
join {{ ref('dim_date') }} d using (date)
where i.is_valid
