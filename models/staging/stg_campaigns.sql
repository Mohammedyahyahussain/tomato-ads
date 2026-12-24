select campaign_id, restaurant_id, start_date, end_date, cpc_bid_inr, daily_budget_inr, objective
from read_parquet('{{ source('campaigns') }}')
