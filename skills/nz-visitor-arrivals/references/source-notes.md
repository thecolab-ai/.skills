# Source notes

- Owner: Stats NZ, using Customs passport records and arrival cards. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/information-releases/?dateFiltersID=379
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=379. Titles like `International travel: October 2026` are used, and news stories are not
- Last verified: 2026-12-30, release of 10 December 2026 for October 2026

Each release page has two workbooks. Only "International visitor arrivals to New Zealand" is read. Its contents sheets name 64 tables, and the title of each table is checked against them.

| Tables in October 2026 | Title | Used by |
|---|---|---|
| 1 and 2 | Monthly and annual visitor arrivals | `total` |
| 3 and 4 | Country of residence of visitors | `origins` |
| 9, 23, 33, 51, 59, 63 and the table after each | State, province, prefecture or country of residence of visitors from one country | `origins --within` |
| 5 to 64, the rest | Key characteristics of visitors, overall or from one place | `profile` |

- Odd-numbered tables are one month and even-numbered tables the year ended with that month. The period line in each table decides, not the number
- Table 1 has split-year columns such as 2025/26. The months before January belong to the first year
- Totals before November 2018 are actual counts and the breakdowns came from a sample. Since then only state and province figures come from a sample
- A port or a last airport is shown with 500 or more arrivals in the newest period, or on average over the last two. At least one is always shown
- `...` in a percent column means not applicable

`scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical. Fixtures: 10 tables of the October 2026 workbook, some shortened.
