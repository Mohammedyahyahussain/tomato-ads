-- Q7 City with the highest CTR
with i as (select city, sum(impressions) impressions from fct_ad_impressions group by 1),
     c as (select city, count(*) clicks from fct_ad_clicks group by 1)
select city, clicks * 1.0 / impressions as ctr
from i join c using (city) order by ctr desc;
