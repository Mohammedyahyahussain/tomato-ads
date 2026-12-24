-- Q9 After launch, AOV at Boost vs non-Boost restaurants (delivered orders, items value).
-- Also pre-launch, to separate selection from effect (difference-in-differences on AOV).
select r.is_advertiser, o.is_post_launch,
       count(*) as delivered_orders, avg(o.items_value_inr) as aov_inr
from fct_orders o join dim_restaurant r using (restaurant_id)
where o.is_delivered
group by 1, 2 order by 2, 1;
