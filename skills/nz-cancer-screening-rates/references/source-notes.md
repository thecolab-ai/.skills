# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/about-us/corporate-publications/health-and-independence-reports
- Data licence: CC BY 4.0 unless otherwise specified
- Declared outbound hosts: www.health.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it works

1. The report index lists each year's report and its publication date.
2. The newest report's `-online-version` page is read. If it does not exist yet (404), the report before it is
   used and `meta.note` says so.
3. Figures are found by title ("Breast screening coverage", "Bowel screening participation", "Cervical screening
   coverage"), never by figure number: breast was Figure 13 in the 2024 report and Figure 9 in the 2025 report.
4. The CSV linked under each figure is read. Values must be fractions from 0 to 1.

`as_at` comes from the report's text ("As of September 2025"). It is empty for earlier years, because the report
does not state their month.

Checked on 30 December 2026: all 28 rows of the three files parse, and the 2025 values match the percentages
written in the report. The 2024 report gave 69.8% for breast screening in 2024 and the 2025 report gives 69.6%.

robots.txt excludes `/publications?` and `/search/`. Neither is used. Fixtures are trimmed text and three real
CSV files, CC BY 4.0, with national totals only.
