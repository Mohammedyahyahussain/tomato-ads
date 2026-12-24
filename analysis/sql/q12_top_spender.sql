-- Q12 Restaurant that spent the most on Boost
select c.restaurant_id, r.name, r.city, sum(c.cost_inr) as spend_inr
from fct_ad_clicks c join dim_restaurant r using (restaurant_id)
group by 1, 2, 3 order by spend_inr desc limit 1;
