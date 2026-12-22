# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/workforce-size
- Second page: https://www.publicservice.govt.nz/data/workforce-data/data-drilldown
- Data licence: CC BY 4.0
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: public-download (CSV files linked from the two pages)
- Authentication: none
- Last verified: 2026-12-22 (staff and spend to 30 September 2026, pay to 30 June 2026)

## Files

| File | Used by |
|---|---|
| Departmental-FTE-changes.csv, Crown-entity-FTE-changes.csv | `headcount` |
| Five-year-trend.csv (goes back to 2000 despite its name) | `headcount --history` |
| CC-agency-quarterly.csv | `contractors` |
| Data-Drilldown.csv, Data-Drilldown-Occupation.csv | `pay`, `occupations` |

The folder name holds the year and quarter, so links are always read from the page.

## Traps handled

- **Contractor spend is cumulative within the July to June year.** Checked on 22 December 2026: department opex at
  30 June 2026 adds up to $442.3 million, which is the page's own 2025/26 full-year figure, and the page labels the
  September figures "year-to-date ... 3 months".
- Some files are Windows-1252 and some UTF-8. Many macron vowels are already lost at the source and appear as `?`, so
  name matching treats `?` as any vowel. Names are returned as published.
- The two staff files give percentages in different forms (`-3.82%` and `-0.0382`). Changes are worked out from the
  staff numbers instead, each date against the one before.
- `Survey Date` in the trend file says 2027 for September 2026. The full date column is used.
- The pay file drops "Ministry of" from names, and blank cells mean suppressed or zero.
- "Total all Agencies" covers only agencies outside the Public Service.

## Tests

Fixtures are rows cut from the live files, keeping their encodings.
