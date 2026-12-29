# Source notes

- Primary owner: Homes Victoria, State of Victoria
- Primary source: https://www.homes.vic.gov.au/applications-victorian-housing-register-vhr
- Data licence: State of Victoria copyright. Limited copying under the Copyright Act 1968 only.
- Declared outbound hosts: www.homes.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the latest quarter in both Applications by type tables on
[Homes Victoria's VHR page](https://www.homes.vic.gov.au/applications-victorian-housing-register-vhr).
Require matching quarters and complete totals. With an area, read the
linked XLSX and verify its period and new applications scope against the
page. Check the two header rows, all areas and the footer. For cells
reported as fewer than five, check only the possible bounds of totals.
The workbook has some starred labels with no key in the table.

These are unpaged sources. `areas_checked` precedes filtering, and
`total` and `returned` count matching rows. The Melbourne calendar
(AEST or AEDT) governs freshness. Flag data over four calendar months
old and reject unfinished quarters.
These are local limits. Figures are subject to revision.

Exit 2 means invalid input including an unknown exact area. Exit 3 means
missing time zone data, 4 blocked or rate limited, 5 network failure and
6 unverified data. Fixtures use September 2026 facts from Homes Victoria,
with synthetic page and workbook structure for offline tests.

Robots.txt excludes search pages from crawling and allows the register page and workbook.
