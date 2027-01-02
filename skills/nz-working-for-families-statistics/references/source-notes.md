# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/working-for-families-statistics/working-for-families-statistics-datasets
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## File

`https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/social-policy/wff-stats/working-for-families-statistics.xlsx`

- About 80 KB. The edition checked was updated in September 2026 and covers tax years 2001 to 2025. The copy at
  Figure.NZ stopped at 2024 with older values for 2020 to 2024, so it is not used.
- `Working for families data` has four blocks, one above the other, found by their titles. `Working for families
  income` has nine columns for each tax year, side by side. The rates sheet is not read.
- Sheets, titles and headings are checked before a figure is read. If one changes, the answer is exit 6.
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/www.ird.govt.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.
- `robots.txt` blocks only `/temp`, `/sitecore` and `/app_data` (read on 30 December 2026).

## Meaning

- "Entitlement" is what families were entitled to for the year, paid by Inland Revenue or Work and Income.
- `-` in the workbook is a credit that did not exist or was not published that year. It is returned as null.
  The Child Tax Credit and the Parental Tax Credit have ended.
- Averages up to 2018 are stored as unrounded divisions. The CLI rounds them to cents.
- Income bands keep "Unknown" (no return filed) and "Rounding adjustment", as published.
- The Minimum Family Tax Credit is left out of the income sheet because few families get it.
- Inland Revenue refined how it counts children in this edition; older published counts are not comparable.
