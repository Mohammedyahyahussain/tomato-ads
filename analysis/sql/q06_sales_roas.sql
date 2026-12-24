-- Q6 ROAS as sales measures it: GMV of delivered orders last-clicked within 24h / ad spend
select (select sum(gmv_inr) from fct_orders where is_attributed) /
       (select sum(cost_inr) from fct_ad_clicks) as sales_roas,
       (select sum(items_value_inr - discount_inr) from fct_orders where is_attributed and is_delivered) /
       (select sum(cost_inr) from fct_ad_clicks) as sales_roas_net_of_discount;
