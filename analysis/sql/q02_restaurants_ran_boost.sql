-- Q2 Restaurants that ran Boost at least once (had a campaign that actually served impressions)
select count(distinct restaurant_id) as restaurants_ran_boost from fct_ad_impressions where impressions > 0;
