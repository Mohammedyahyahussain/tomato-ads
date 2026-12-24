-- Q8 Cuisine that converts clicks to orders best (24h, delivered)
select cuisine, count(*) as clicks, avg(led_to_order_24h::int) as conversion_rate
from fct_ad_clicks group by 1 order by conversion_rate desc;
