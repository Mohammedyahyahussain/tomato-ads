-- Q14 All-India GMV, week 21 (24-30 Aug) vs week 20 (17-23 Aug)
with w as (select week_num, sum(gmv_inr) gmv from agg_city_day where week_num in (20, 21) group by 1)
select (select gmv from w where week_num = 20) as wk20_gmv,
       (select gmv from w where week_num = 21) as wk21_gmv,
       (select gmv from w where week_num = 21) - (select gmv from w where week_num = 20) as change_inr,
       (select gmv from w where week_num = 21) / (select gmv from w where week_num = 20) - 1 as change_pct;
