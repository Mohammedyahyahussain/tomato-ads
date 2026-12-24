-- Boost rollout: early cities launched 1 Jun 2026, late cities 27 Jul 2026.
select
    city,
    case when city in ('Bengaluru','Hyderabad','Pune','Chennai') then 'early' else 'late' end as rollout_cohort,
    case when city in ('Bengaluru','Hyderabad','Pune','Chennai') then date '2026-06-01'
         else date '2026-07-27' end as boost_launch_date
from (select distinct city from {{ ref('stg_restaurants') }})
