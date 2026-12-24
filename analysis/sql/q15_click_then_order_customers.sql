-- Q15 Distinct customers who clicked an ad and then ordered (delivered) from that restaurant.
-- Headline uses the 24h attribution window; "any time after the click" shown for reference.
select (select count(distinct customer_id) from fct_orders where is_attributed and is_delivered) as customers_24h,
       (select count(distinct o.customer_id)
          from fct_orders o
          join (select customer_id, restaurant_id, min(click_ts) first_click from fct_ad_clicks group by 1, 2) f
            using (customer_id, restaurant_id)
         where o.is_delivered and o.order_ts >= f.first_click) as customers_any_time_after;
