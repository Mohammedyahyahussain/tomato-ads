-- One row per order. Fixes found in the raw export:
--  * 1,200 duplicate rows (same order_id). 1,197 are exact copies; 3 have a NULL customer_id
--    in one copy, so we keep the copy that has a customer_id.
--  * City spelling variants (Bangalore, Bombay, Calcutta, New Delhi) mapped to the 9 canonical cities.
with ranked as (
    select *,
           row_number() over (partition by order_id
                              order by (customer_id is null), order_ts) as rn
    from read_parquet('{{ source('orders') }}')
)
select
    order_id,
    restaurant_id,
    customer_id,
    case city when 'Bangalore' then 'Bengaluru'
              when 'Bombay'    then 'Mumbai'
              when 'Calcutta'  then 'Kolkata'
              when 'New Delhi' then 'Delhi'
              else city end                         as city,
    order_ts,
    cast(order_ts as date)                          as order_date,
    platform,
    app_version,
    payment_method,
    items_value_inr,
    delivery_fee_inr,
    discount_inr,
    status
from ranked
where rn = 1
