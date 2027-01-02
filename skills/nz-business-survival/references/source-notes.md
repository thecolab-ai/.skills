# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/information-releases/new-zealand-business-demography-statistics-at-february-2026/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=89. The list also holds news stories, so only titles like `New Zealand business demography statistics: At February YYYY` are used
- Last verified: 2026-12-30, release of 30 October 2026. The next is due in October 2027

The one XLSX workbook on the page has the two tables used. They are found by title in cell A3, not by number.

| Table in 2026 | Title starts | Rows |
|---|---|---|
| 11 | Survival rates of enterprise births by industry (ANZSIC06) | 19 industries and "All industries" |
| 12 | Survival rates of enterprise births by employee count size group | 7 sizes and "All size groups" |

- One row has only reference years as numbers. A block starts with `Enterprise births in YYYY`
- `…` means not applicable: the reference year is not after the start year. Any other blank or marker is reported with `percent: null` and `marker`
- Percentages are published as whole numbers
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixture: both tables, with the start years 2016, 2021 and 2024.
