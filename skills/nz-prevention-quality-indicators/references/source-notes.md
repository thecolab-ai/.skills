# Source notes

- Primary owner: Health Quality and Safety Commission
- Primary source: https://www.hqsc.govt.nz/our-data/prevention-quality-indicators/
- Data licence: HQSC copyright, reproduction with attribution
- Declared outbound hosts: www.hqsc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## How it works

`scripts/cli.py` reads one page, `body.html`, the table frame inside the Commission's public indicators page. It is SAS
output in Windows-1252 and holds all 14 indicators for 20 districts. The same tables are offered as one CSV each.

- A title table above each data table gives the code, name, age range and denominator. Units are read from it.
- Column headings such as `_2025Q4` are the quarter a 12-month period ends in. `_2025Q4_N` and `_2025Q4_D` are the newest
  numerator and denominator.
- The newest rate must equal its own numerator over denominator, within rounding. A row that does not is left out and
  named, because it would mean the columns have moved.
- A dot is SAS's mark for a missing value. On 30 December 2026 it appeared only for low birth weight and amputation in
  small districts. The page does not explain it.
- PQI codes 04 and 06 are not published by the Commission.

On 30 December 2026 all 14 tables (280 district rows, eight quarters each) were read. All 268 rows with no dot matched
their numerator and denominator. The newest period ended on 31 December 2025 and the file was last modified on 28 May
2026. `stale` appears 500 days after the newest period.

Low birth weight is 375 of 39,336 newborns for 2025 across all districts, about 1 in 100. That is far below what
maternity statistics usually show, so the indicator seems to catch only some births. The skill adds a caution.

The fixture is the real page with styling removed. It holds district totals only.
