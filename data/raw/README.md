# Tomato Ads dataset (India AI Open, Round 2, Data Analyst Scale)

Six months (6 April to 4 October 2026), 9 cities, about 1.6 million rows. Times are IST.

| File | Grain | Notes |
|---|---|---|
| orders.csv | one row per order attempt | status: delivered, cancelled, payment_failed. Values in INR. |
| ad_clicks.csv | one row per Boost click | cost_inr is what the restaurant paid for the click |
| ad_impressions.csv | campaign x day | impressions served and viewable |
| campaigns.csv | one row per Boost campaign | start and end dates, bid, daily budget |
| restaurants.csv | one row per restaurant | city, cuisine, rating |
| sessions.csv | city x day x platform x app version | app sessions (traffic) |
| calendar.csv | city x day | rain in mm, festivals |

Boost launched in Bengaluru, Hyderabad, Pune and Chennai on 1 June 2026 and in the other five cities on 27 July 2026. Restaurants chose whether to buy it.

The data is as exported from production. Check it before you trust it.
