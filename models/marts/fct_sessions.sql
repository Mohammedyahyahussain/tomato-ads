select s.city, s.date, d.week_num, s.platform, s.app_version, s.sessions
from {{ ref('stg_sessions') }} s
join {{ ref('dim_date') }} d using (date)
