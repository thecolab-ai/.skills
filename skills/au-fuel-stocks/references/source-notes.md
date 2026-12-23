# Source notes

- Primary owner: Australian Government Department of Climate Change, Energy, the Environment and Water
- Primary source: https://data.gov.au/data/dataset/australian-petroleum-statistics
- Data licence: Workbook CC BY 4.0 with exclusions. Catalogue CC BY 3.0 Australia.
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the single XLSX from the data.gov.au CKAN package_show API,
id australian-petroleum-statistics. The monthly series has a publication
lag. Require a completed reporting month one to three calendar months
behind UTC. Both sheets must show that month unless one has a damaged
date in the same row where the other confirms the release. In that case
report the skipped row and leave its values unknown. Never infer a date
from position alone. No paging.

Resolve worksheet relationships for Stock volume by product and
Consumption cover. Match each header including units. The first day
Excel date labels the reporting month. Read published numbers directly.
The separate COE total column and other stock measures are excluded.
The workbook notes use prior 12 months of sales for refined products
and refinery intake for crude and feedstocks. The CLI does no calculation.

Fixtures contain selected cells from September and October 2026 and
their headers. Tests construct a small workbook around those values.
Exit 2 indicates bad filters or absent month, 4 blocked or limited,
5 network error and 6 changed, stale or unverifiable data.
