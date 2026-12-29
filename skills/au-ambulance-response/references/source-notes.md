# Source notes

- Primary owner: Productivity Commission
- Primary source: https://www.pc.gov.au/ongoing/report-on-government-services/health/ambulance-services/
- Data licence: CC BY 4.0 for Commission material
- Declared outbound hosts: www.pc.gov.au, assets.pc.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Discover the annual section 11 XLSX on the current report page. Read the
release date and named worksheet. The spreadsheet includes jurisdiction
notes absent from the CSV. Preserve note continuations and match columns
by their header. Keep the financial years in published order and reject
a missing year, inconsistent percentiles or a missing notes section.
The latest year ends in June before publication. Flag releases older
than 550 days to allow for annual publication delays.
Reject redirects on both downloads. Keep source markers `na` and `..`
separate from unreadable times. An isolated spreadsheet error preserves
the other times and identifies the affected area and percentile. If
all four cells are unreadable, exit 6. Also exit 6 if either area in the
selected year has a 90th percentile below its median. Equal values are valid.

Fixture excerpt from the 2026 report, Table 11A.5, with all jurisdictions
and one financial year. Source: based on Productivity Commission data.
© Commonwealth of Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for Commission material. The CLI reformats data and retains source notes.

Productivity Commission robots.txt asks for at least two seconds between requests to www.pc.gov.au. Each lookup reads that host once and downloads the workbook from assets.pc.gov.au.
