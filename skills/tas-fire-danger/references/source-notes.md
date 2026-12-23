# Source notes

- Primary owner: Tasmania Fire Service
- Primary source: https://www.fire.tas.gov.au/fire-danger-rating/summary/
- Data licence: Personal non-commercial use only, no redistribution
- Declared outbound hosts: www.fire.tas.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the public forecast summary once without a cache. Its list, table
and map use embedded window.forecastGeojson data. Decode the assigned
JSON without running page scripts. Require matching copies, 11 distinct
Tasmanian districts and four consecutive days per district. Discard
geometry. Read the label and index independently.

latest_data is properties.issueTime converted from UTC to Australia/Hobart.
Reject a forecast over 25 hours old or more than five minutes ahead.
The first period must start today or tomorrow local time. Each period
must cover one local calendar day, including daylight saving changes.

Bad input uses exit 2, missing zone data 3, blocked or rate-limited
requests 4, network failures 5 and invalid or stale forecasts 6.
Treat failures as unknown. The fixture uses synthetic values in the
observed period schema to respect the site restrictions.
