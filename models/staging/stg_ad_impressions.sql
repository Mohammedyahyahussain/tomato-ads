-- Campaign x day impressions. Flags rows outside the campaign window (271 rows).
select
    i.campaign_id,
    m.restaurant_id,
    i.date,
    i.impressions,
    i.viewable_impressions,
    i.date between m.start_date and m.end_date as is_valid
from read_parquet('{{ source('ad_impressions') }}') i
left join read_parquet('{{ source('campaigns') }}') m using (campaign_id)
