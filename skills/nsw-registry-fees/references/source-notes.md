# Source notes

- Primary owner: NSW Registry of Births, Deaths & Marriages
- Primary source: https://www.nsw.gov.au/departments-and-agencies/births-deaths-marriages/fees-and-processing-times
- Data licence: CC BY 4.0 subject to exceptions in SKILL.md
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
One public page contains the schedule. The CLI checks section order, table widths, service columns and dates before filtering. The birth fixture contains two sections from the NSW Government page.

`fees_as_of` is the Registry's stated date. `latest_data` is the page modification date. A fee date before the current July–June financial year fails as potentially stale. Counts refer to topics. Invalid input exits 2, missing time zone 3, blocked requests 4, network failures 5 and unverifiable schedules 6.
