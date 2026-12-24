-- Q10 Week with the lowest GMV in Kolkata and the fall vs the previous week
with w as (select week_num, min(date) week_start, sum(gmv_inr) gmv from agg_city_day where city = 'Kolkata' group by 1)
select week_num, week_start, gmv,
       lag(gmv) over (order by week_num) as prev_week_gmv,
       gmv - lag(gmv) over (order by week_num) as change_inr,
       gmv / lag(gmv) over (order by week_num) - 1 as change_pct
from w order by gmv asc limit 1;
