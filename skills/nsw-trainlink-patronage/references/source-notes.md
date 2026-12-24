# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=nsw-trainlink-regional-train-and-coaches-statistics
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Resolve the active Train and Coach Services workbook through its public
CKAN resource ID on each call. Check the full byte count and use the
date portion of last_modified as printed. No paging.

Check the worksheet name, financial year headings and July to June labels.
Use physical cell references. The Coach marker is on the first coach row.
Ignore totals, including formulas that display zero in future months.
Only service figures establish reporting coverage. latest_data is the
maximum reported month. Warn if more than two months behind Sydney time.

The fixture keeps headings and selected service cells from the workbook
modified 10 December 2026, with shared strings resolved. Offline tests
renumber the trimmed rows, rebuild a miniature workbook and exercise
missing data, ranges and column changes. Live smoke reads service ST21.
