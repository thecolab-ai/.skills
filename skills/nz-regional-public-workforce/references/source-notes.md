# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/regional-workforce
- Data licence: CC BY 4.0 (https://www.publicservice.govt.nz/terms-and-conditions-copyright)
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: public-download (two CSV files linked from the page)
- Authentication: none
- Last verified: 2026-12-30 (years 2000 to 2026)

## Files

The folder name changes with each release, so the links are read from the page each time. There is no `robots.txt` (404).

| File | Columns | Rows |
|---|---|---|
| Public-Service-staff-by-region.csv | Full Time Equivalent, Region (Name), SURVEY_YEAR (a 30 June date) | 463 |
| Public-Sector-Workforce-headcount.csv | Year, Regional Council, Sector, Employees | 3,395 |

- "All" is the national row (shown as New Zealand). "Area Outside" is shown as Area outside the regions.
- Overseas and Unknown are counted for the Public Service only. Area outside the regions has no Public Service row.
- "SoEs" and "Other Govt Entities" are spelled out. A sector the skill does not know is shown as the file has it.
- The headcount file gives no day or month. The page does not say when in the year it was counted.

## Checked on 30 December 2026

- Both files read with nothing skipped or repeated.
- The regions add up to the national Public Service row exactly in all 27 years, and to the other sectors' within 465
  people (rounding).
- The page says 41.2% of the Public Service is in Wellington and about 126,300 of 419,300 central government employees are
  in Auckland. The files give the same.

## Tests

The CSV fixtures are cut from the live files (2025 and 2026, and a few older rows). `page.html` holds the live file links.
