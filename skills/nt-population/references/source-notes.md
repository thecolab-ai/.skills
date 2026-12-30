# Source notes

- Primary owner: Health Statistics and Informatics, NT Health
- Primary source: https://data.nt.gov.au/dataset/nt-government-regions-1986-2025
- Health districts: https://data.nt.gov.au/dataset/population-estimates-for-health-districts-1971-to-2025
- Data licence: Creative Commons Attribution for regions, unspecified for districts
- Declared outbound hosts: data.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The December 2025 report described service region data as available by request. The updated February 2026 catalogue explicitly provides an open download with attribution. This skill uses that release. Only service region rows are excerpted for the fixture. The district test uses substitute data.

Use the portal page and its linked XLSX directly. The portal disallows API crawling and requests a ten-second crawl delay. Space queries accordingly. Both releases end in 2025. The update date is the dataset date in the portal. Reject future dates and updates outside 2026. Warn on updates older than 400 days using the Darwin calendar (ACST). This freshness guard is local. The portal lists updates as required.

The workbook stores lower bounds as 0- and 5- in the regional series, 00- and 05- for districts, then five-year steps ending with 85+. Require each combination of selected age band, sex and status once per requested area, with the same revision label. Preserve source area labels. The portal lists a single workbook per geography without paging.

Run scripts/test_contract.py offline and scripts/smoke_test.py live. Exit 2 means invalid input or unknown area in a complete workbook, 4 blocked or rate limited, 5 fetch failure, 6 changed or unverifiable data.
