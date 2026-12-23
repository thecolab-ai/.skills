# Source notes

- Primary owner: Therapeutic Goods Administration
- Primary source: https://apps.tga.gov.au/PROD/MSI/Search/Index?shortagetype=All
- Data licence: Restricted Commonwealth copyright, see SKILL.md
- Declared outbound hosts: apps.tga.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [active export](https://apps.tga.gov.au/Prod/msi/Search?shortagetype=All&exportType=Excel)
is a UTF-8 CSV with a preamble despite the Excel parameter. The CLI requires
the entire public HTML list and CSV to contain the same unique IDs. An update
between requests can cause a mismatch. Retry later. There is no paging.
The export omits the archive but includes some resolved reports.

Dates in rows are Australian day/month/year and returned as ISO calendar dates.
For freshness the CLI accepts generation times 7 hours through 11 hours 5 minutes
ahead of UTC wall time. This allows for mainland Australian offsets, up to one
hour of delay at UTC+8 and five minutes of clock skew at UTC+11. The report
does not identify the server zone. Older row dates can be valid in a fresh export.

Fixtures keep the export layout and substitute synthetic data. Contact and
management text are excluded from results.
