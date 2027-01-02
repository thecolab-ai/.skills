# Source notes

- Owner: Stats NZ, using data from the Accident Compensation Corporation. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/topics/injuries/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=63. Titles like `Injury statistics – work-related claims: 2025` are used
- Last verified: 2026-12-30, release of 23 September 2026. The next is due in September 2027

The page has four workbooks. Only "trends tables for 2002–2025" is read. Tables are found by the title in cell A3.

| Trends table | Title | Used by |
|---|---|---|
| 1 | Claims for work-related injuries | `summary` |
| 2 | Number of claims for work-related injuries | `claims` |
| 4 | Incidence rates for work-related injury claims | `rates` |

- Year headings can carry a footnote or `(P)`: `2016(4)`, `2025 (P)`
- A row's label is in column A, B or C. B is a part or subtotal of the group above it, and C is an injury type
- `..` means figure not available. In 2002 to 2008 this is an industry coding fault at source
- Table 5 holds an experimental industry series that fills those years. Table 3 holds percentages. Neither is read
- Occupations use the 1999 classification (NZSCO), and industries use ANZSIC 2006
- Rates by ethnic group are only in the single-year workbooks, which are not read
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixture: the three tables, with selected rows and all years.
