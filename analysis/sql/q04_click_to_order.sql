-- Q4 Share of Boost clicks followed by a delivered order (same customer, same restaurant, within 24h)
select avg(led_to_order_24h::int) as click_conversion_rate from fct_ad_clicks;
