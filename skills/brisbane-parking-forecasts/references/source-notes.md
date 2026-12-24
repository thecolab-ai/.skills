# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/parking-occupancy-forecasting/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the [catalogue](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/parking-occupancy-forecasting)
for quarterly coverage, licence and field definitions, then its records API
for one zone and date. The sample retains selected metadata and one day's
records. A request can have at most 24 distinct hourly starts. Check the
reported total against the response even with a page limit of 100. Skip
both entries for duplicate hours.

On verification, catalogue coverage ran from 1 January to 31 March 2027.
Grouping records by date showed days 4–12 missing in each covered month
and days 1–3 present through December. Reject dates susceptible to reversal,
dates outside the stated period, past dates and expired datasets. The source
does not specify when each forecast was produced.

Exit 2 for invalid input, unsupported dates or no match, 4 blocked or rate
limited, 5 unavailable and 6 for ambiguous dates or unverifiable data.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
