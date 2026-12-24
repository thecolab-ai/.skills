# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/scheme-providers-payments
- Data licence: © Crown copyright, Inland Revenue, CC BY 4.0 with exceptions
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use one workbook from the [KiwiSaver downloads](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets).
The monthly Payments to Providers sheet uses month starts. The annual
Payments to providers 1 sheet begins in June 2008, earlier than the download
summary. The annual HTML table rounds to whole millions. The CLI reports
the workbook figures as decimal strings, removing Excel floating point
noise at eight places in NZD millions. It never sums or prorates figures.

Check titles, gross basis, exclusions, labels, dates, source notes and
year-end boundaries. Require consecutive months covering at least the last
13 reported months or consecutive June years. Reject future periods and
workbooks ending more than 70 days ago (monthly) or 490 days ago (annual).
No paging. Fixtures excerpt the first and last columns plus dates and notes.

Invalid or unavailable period exits 2, access refusals 4, network failures 5
and stale or unverifiable data 6. A hidden sheet, hidden selected period or
changed exclusion text prevents verification. A hidden category or damaged
amount or label leaves the other categories readable with a named skip. The two totals include components.
