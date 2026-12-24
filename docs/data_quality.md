# Data quality checks

The README warned that the data is 'as exported from production'. What I found and did:

| check | rows | action |
|---|---|---|
| orders: duplicate rows removed | 1,200 | kept one row per order_id (prefer the copy with customer_id) |
| orders: city spelling variants fixed | 369 | mapped to Bengaluru/Mumbai/Kolkata/Delhi (matches restaurant city) |
| orders: missing customer_id | 397 | kept for GMV, cannot be attributed to a click |
| clicks: outside campaign dates | 368 | excluded from spend/CTR (pre-launch test traffic) |
| impressions: outside campaign dates | 271 | excluded |
| orders: app 7.4.0 (Kolkata, 24-29 Aug) payment failures | 618 | real event, not a data error: this is the week-21 root cause |

Also checked and fine: every order's restaurant exists, no order before a restaurant was onboarded, no negative or zero values, viewable impressions never exceed impressions, no campaign-day has more clicks than impressions, clicks always match their campaign's restaurant.
