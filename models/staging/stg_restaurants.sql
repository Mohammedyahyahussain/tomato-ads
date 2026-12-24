select restaurant_id, name, city, cuisine, rating, avg_item_price, onboarded_at
from read_parquet('{{ source('restaurants') }}')
