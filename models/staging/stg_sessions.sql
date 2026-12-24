select city, date, platform, app_version, sessions
from read_parquet('{{ source('sessions') }}')
