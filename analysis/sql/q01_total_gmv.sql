-- Q1 Total GMV over six months (delivered orders, items value, deduplicated)
select sum(gmv_inr) as total_gmv_inr from fct_orders;
