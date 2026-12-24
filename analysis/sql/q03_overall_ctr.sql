-- Q3 Overall CTR = valid clicks / served impressions (viewable-based CTR shown for reference)
select (select count(*) from fct_ad_clicks) * 1.0 / (select sum(impressions) from fct_ad_impressions) as ctr_served,
       (select count(*) from fct_ad_clicks) * 1.0 / (select sum(viewable_impressions) from fct_ad_impressions) as ctr_viewable;
