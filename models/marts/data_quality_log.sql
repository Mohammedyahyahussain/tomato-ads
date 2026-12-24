-- What we found in the raw export and what we did about it.
select 'orders: duplicate rows removed' as check_name,
       (select count(*) from read_parquet('{{ source('orders') }}')) - (select count(*) from {{ ref('stg_orders') }}) as rows_affected,
       'kept one row per order_id (prefer the copy with customer_id)' as action
union all
select 'orders: city spelling variants fixed',
       (select count(*) from read_parquet('{{ source('orders') }}') where city in ('Bangalore','Bombay','Calcutta','New Delhi')),
       'mapped to Bengaluru/Mumbai/Kolkata/Delhi (matches restaurant city)'
union all
select 'orders: missing customer_id', (select count(*) from {{ ref('stg_orders') }} where customer_id is null),
       'kept for GMV, cannot be attributed to a click'
union all
select 'clicks: outside campaign dates', (select count(*) from {{ ref('stg_ad_clicks') }} where not is_valid),
       'excluded from spend/CTR (pre-launch test traffic)'
union all
select 'impressions: outside campaign dates', (select count(*) from {{ ref('stg_ad_impressions') }} where not is_valid),
       'excluded'
union all
select 'orders: app 7.4.0 (Kolkata, 24-29 Aug) payment failures',
       (select count(*) from {{ ref('stg_orders') }} where app_version = '7.4.0' and status = 'payment_failed'),
       'real event, not a data error: this is the week-21 root cause'
