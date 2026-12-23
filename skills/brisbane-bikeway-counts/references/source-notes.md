# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/bikeway-counts/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the counts schema and automatic directory entries from OpenDataSoft.
Check total_count and the unique site IDs. A column uses the lower-case
site ID and a mode suffix. Every count column must join to the directory.
The site labels are from the directory and lack individual revision dates.

Read at most two rows ordered by date descending. Check for duplicate
dates and missing fields. latest_data means the day returned. The sample
trims metadata, sites and two days with counts adjusted to match.
Exit 2 covers no match or invalid filters, 4 blocked requests or rate
limits, 5 network failures and 6 malformed or incomplete responses.
