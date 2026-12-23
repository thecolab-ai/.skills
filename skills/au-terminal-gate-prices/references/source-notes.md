# Source notes

- Primary owner: Australian Institute of Petroleum
- Primary source: https://aip.com.au/pricing/terminal-gate-prices/
- Data licence: All rights reserved by Australian Institute of Petroleum
- Declared outbound hosts: aip.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

ORIMA Research prepares these daily averages for AIP with information
from BP Australia, Ampol, Viva Energy Australia and ExxonMobil. These
are bulk wholesale prices. The separate retail and historical downloads
are outside this lookup.

The two tables share one page without pagination. Validate both headings,
all five date columns and all seven cities before filtering. The freshness
guard uses the Sydney calendar (including daylight saving) as a reference
for the Australian business date. The seven-day cutoff is a local check,
not a publication guarantee. Python needs the Australia/Sydney time zone.

The fixture keeps the table structure with invented prices. No AIP price
series is bundled. Blocked requests and unavailable sources exit 4 and 5
respectively. Changed tables and stale dates exit 6.
