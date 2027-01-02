# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://www.dia.govt.nz/Resource-material-Corporate-Publications-Annual-Reports
- Declared outbound hosts: www.dia.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

1. The list of reports, https://www.dia.govt.nz/Resource-material-Corporate-Publications-Annual-Reports
2. The report's contents page, such as https://www.dia.govt.nz/Annual-Report-2025-2026
3. The part named "Assessment of operations", such as https://www.dia.govt.nz/Annual-Report-2025-2026---3

The skill follows the links in that order, so a new report is found without a change here. On 2026-12-30 the
2025/26 report held 135 measures: 111 marked met, 14 marked not met and 10 without either mark. The same part of
2024/25, 2023/24 and 2022/23 holds no tables on the web, only a PDF.

## Layout facts the parser relies on

- An `h4` names an appropriation, or a category when it starts with "Category:". Other `h4` headings are parts
  such as "How we performed".
- A measures table has six columns: ID, measure, actual of last year, standard, actual, standard met. A first
  line above the header gives the appropriation's published total. One-cell rows are subject lines.
- Marks are images. "Green tick" and "Standard has been met" mean met. "Standard has not been met" means not met.
  One measure has a yellow tick (on track). Measures 2.75 and 2.76 have an empty cell although the result is
  below the standard; the appropriation's total of 12 out of 15 counts them as not achieved.
- Notes are paragraphs after the table, numbered again in each category. A note can run over several paragraphs
  or a list.
- Spending tables start with "Actual YEAR $000".

Terms checked: https://www.dia.govt.nz/Copyright (CC BY 4.0). robots.txt disallows `/*.pdf` and `/search`.
No PDF is fetched. Fixtures are trimmed copies of the three pages.
