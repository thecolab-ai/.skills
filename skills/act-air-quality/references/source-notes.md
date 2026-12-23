# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/resource/94a5-zqnn.json
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [ACT monitoring network](https://www.act.gov.au/environment/air-quality/air-pollutants-and-what-we-monitor)
has three stations. The Socrata query requests four records sorted newest first.
All three stations must occur once at the newest hour and the fourth record
must be older. That covers one hour without paging into history. Filtering is
local. Data more than three hours old or in the future fails closed.

Use [dataset metadata](https://www.data.act.gov.au/api/views/94a5-zqnn)
for column definitions. The CLI selects pm2_5_1_hr and pm10_1_hr explicitly,
alongside o3_1hr, no2, co and aqi_site. The unqualified pm2_5 and pm10 columns
represent different periods. latest_data is the observation timestamp,
retrieved_at the UTC request completion time.

Run scripts/test_contract.py offline and scripts/smoke_test.py for one live
request with Python 3. Invalid input exits 2, blocked or rate-limited requests
4, network failures 5 and inconsistent data 6.
