# Source notes

- Primary owner: Safe Work Australia
- Primary source: https://data.safeworkaustralia.gov.au/datasets/work-related-fatalities-data
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: data.safeworkaustralia.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the annual XLSX from the dataset page. Check its catalogue
period against the Cover page, then read the selected calendar or financial year location
tables by sheet name and join by state label and year. Warn for a release
older than 550 days (allowing for annual publication delays). Reject inconsistent
years or headers, changed table dimensions or non-reconciling complete counts.
Omit locations whose labels cannot be uniquely joined across the selected
pair of tables and report the affected codes. Never infer them by row order.
Preserve incomplete individual cells as null with the source marker.

The catalogue links the data dictionary (location and year of death)
and explanatory notes (rates per 100,000 workers). The broader database
also records bystanders. These tables match the worker series in
[Key WHS statistics](https://data.safeworkaustralia.gov.au/reports/key-whs-statistics-australia/latest-release).

Fixture adapted from the 2025 workbook, cover and location cells only.
© Commonwealth of Australia, Safe Work Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
