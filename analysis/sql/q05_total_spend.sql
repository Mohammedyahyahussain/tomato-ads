-- Q5 Total ad spend (valid clicks). Raw export including 368 out-of-window clicks shown for reference.
select (select sum(cost_inr) from fct_ad_clicks) as ad_spend_inr,
       (select sum(cost_inr) from stg_ad_clicks) as ad_spend_inr_incl_invalid;
