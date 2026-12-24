-- Q13 Share of ad spend from the top 10% of advertisers (by spend)
with s as (select restaurant_id, sum(cost_inr) spend from fct_ad_clicks group by 1),
     r as (select *, row_number() over (order by spend desc) rk, count(*) over () n from s)
select sum(spend) filter (where rk <= ceil(n * 0.10)) / sum(spend) as top10pct_share,
       ceil(max(n) * 0.10) as advertisers_in_top10pct, max(n) as advertisers
from r;
