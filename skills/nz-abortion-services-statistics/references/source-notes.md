# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/publications/abortion-services-new-zealand-annual-report-2026
- Data licence: CC BY 4.0
- Declared outbound hosts: www.health.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it works

`scripts/cli.py` reads the sitemap, takes the newest address ending `annual-report-20NN`, checks the title and
publication date on that page, and opens the `.docx` beside the PDF. `scripts/word.py` reads the Word tables. The
address wording has changed between editions, so it is not hard-coded.

- Tables are found by caption wording, because their numbers move between editions (district of service was Table 3-3 in
  the 2024 report and Table 2-3 in 2025 and 2026). The caption's year must match the report.
- `national` and `home` come from the report for that year. `service` and `channels` come from the newest report, which
  carries earlier years.
- The 2021 to 2023 reports (data for 2020 to 2022) were not checked and are not read.
- When the newest report has no Word file yet, the one before is read and `edition_warning` says so.

On 30 December 2026 the 2024, 2025 and 2026 reports were read. In 2025 the 17 listed districts add to 12,401 and DECIDE
is 5,559, 10 short of the national 17,970. The report does not explain the gap.

Fixtures are the real captions and tables of the 2026 and 2024 reports with formatting removed, CC BY 4.0. They hold
the report's published totals only, with its small counts already suppressed.
