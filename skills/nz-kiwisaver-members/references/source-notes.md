# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/joining/member-demographics/number-and-age-of-kiwisaver-members
- Data licence: Adapted from Inland Revenue, Crown copyright CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[IRD's KiwiSaver datasets](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets)
include monthly and annual XLSX downloads. Read one workbook per lookup.
Use the monthly Demographics sheet or annual Demographics 7 sheet.
The first day in a monthly column is a month label. Annual columns give
30 June. IRD says annual data is due by 30 September.

Check continuous periods, table headings, age labels and the published
total against all available components. Reject future periods and, as a
local freshness check, monthly tables ending over 70 days ago or annual
tables ending over 490 days ago. Revisions can affect earlier observations.
Count missing or unreadable values as skipped except for the expected
combined age band before 2016. Fixtures retain the headers and selected
columns from each workbook. Dates use the Excel 1900 system.

Invalid or unavailable periods exit 2, blocked access 4, network failures 5
and unusable or inconsistent tables 6.
