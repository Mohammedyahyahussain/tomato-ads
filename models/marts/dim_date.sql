-- Week = calendar week Monday-Sunday. week_num 1 = Mon 6 Apr 2026 (first day of data),
-- so "week 21" = 24-30 Aug 2026. ISO week kept for reference.
select
    d::date                                            as date,
    cast(floor(datediff('day', date '2026-04-06', d::date) / 7) + 1 as integer) as week_num,
    cast(date_trunc('week', d::date) as date)          as week_start,
    cast(isodow(d::date) as integer)                   as day_of_week,
    cast(week(d::date) as integer)                     as iso_week,
    strftime(d::date, '%Y-%m')                         as month,
    isodow(d::date) in (6, 7)                          as is_weekend
from range(date '2026-04-06', date '2026-10-05', interval 1 day) t(d)
