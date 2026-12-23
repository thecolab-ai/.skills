# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/key-indicators
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

All eight tables appear in the initial HTML. Each of the 38 indicator rows
has a link to its own release. No single release date applies to the whole
page. Some series update quarterly or less often. The CLI flags periods
ending more than 100 days ago for review, including legitimate slower series.
This threshold is a local check, not an ABS publication schedule.

Unknown or empty filters exit 2, missing Sydney zone data 3, blocked or
rate-limited requests 4, network failures 5 and invalid tables 6. Changes
to section counts or columns, missing values, future periods and snapshots
with no period ending in the last 100 days fail closed. Verify any change in
coverage against the ABS page before adjusting counts.
