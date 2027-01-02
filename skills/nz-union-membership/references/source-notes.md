# Source notes

- Primary owner: Registrar of Unions, Companies Office, MBIE
- Primary source: https://www.companiesoffice.govt.nz/all-registers/registered-unions/annual-return-membership-reports/
- Data licence: CC BY 4.0, Ministry of Business, Innovation and Employment (published annual reports; register contents and public notices are excluded)
- Declared outbound hosts: www.companiesoffice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

The index page links one page a year, `/2021/` to `/2025/` when checked. Returns are due by 1 June for the count at
1 March. The 2025 report was last changed on 25 May 2026 (`article:modified_time`, given as `page_updated`).
`latest_data` is the 1 March the counts are for.

Each page has three tables, found by their headings:

- Trends: a blank first heading, then five years. Values are kept as published text.
- Industry: gender columns differ by year. 2021 has two columns where later years have one. Only 2025 has totals.
- Unions: name and count. Non-returns are `N/R`, `NR`, `NR [1]` or `N/R ( See footnote 1 )`. Some counts also carry a
  footnote number, such as `30,554 [7]`. Footnotes are a list under the table, numbered by position. 2022 has one `-`.

All 645 union rows in the five reports were read on 30 December 2026. The rows read as filed and not filed match the
report's own text for 2025 (105 and 15). A row that cannot be read is left out, named and marked partial. More than one
row in six unreadable is treated as a changed page.

[robots.txt](https://www.companiesoffice.govt.nz/robots.txt) asks for five seconds between requests, which the script
keeps, and allows these pages.
