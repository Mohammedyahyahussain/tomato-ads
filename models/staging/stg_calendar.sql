select date, city, rain_mm, is_festival, festival_name
from read_parquet('{{ source('calendar') }}')
