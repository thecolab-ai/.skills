# Source notes

- Primary owner: Ministry of Education, via Figure.NZ
- Primary source: https://figure.nz/table/ivFVQB4WnSXttlXS
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Ministry of Education, "Tertiary Education Participation:
  Provider based enrolments", on https://www.educationcounts.govt.nz/statistics/tertiary-participation.
  That site refuses automated file downloads (HTTP 403), so this skill does not use it.
- Read from: Figure.NZ, which serves the Ministry's own workbook at
  `/table/<id>/download-source-dataset`. The file name says `.xls`; it is `.xlsx`.
- Two Figure.NZ tables come from this one workbook: `ivFVQB4WnSXttlXS` (domestic and
  international, latest year) and `ApY3Jd6XDkqFcAPP` (domestic by ethnic group).
- Current edition: found through `https://figure.nz/search/?query=tertiary+provider+qualification&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the tables. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.
- Verified 30 December 2026 against the 2025 data released in March 2026. Annual release.

## Layout

- `ENR.35`: subsector, provider, domestic or international, year, then one column per
  level and a total. Ten years for each of International, Domestic and Total.
- `ENR.36`: subsector, provider, ethnic group, year, then the same columns. Domestic
  students only.
- Sheets are found by their column headings, not their numbers.
- Names stand in merged cells. Excel shows the first cell of a merged block; **older names
  remain hidden in the cells under it**. In `ENR.36`, the block shown as Toi Ohomai holds
  the hidden name Tai Poutini Polytechnic, and Ara holds Christchurch Polytechnic. Only the first
  cell of each block is read.
- Guard: each provider's "Total" ethnic rows must equal its Domestic rows in `ENR.35`. A
  provider for which they differ is not answered. On 30 December 2026 all 32 blocks agreed.
