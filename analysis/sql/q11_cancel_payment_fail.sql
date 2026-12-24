-- Q11 Share of order attempts cancelled and failed at payment
select avg((status = 'cancelled')::int) as cancelled_share,
       avg((status = 'payment_failed')::int) as payment_failed_share,
       count(*) as order_attempts
from fct_orders;
