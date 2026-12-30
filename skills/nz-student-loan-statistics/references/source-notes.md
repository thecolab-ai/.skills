# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/datasets-for-student-loan-statistics
- Data licence: Crown copyright, CC BY 4.0 with exclusions
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the dated XLSX linked from the quarterly listing. Reject future
dates and warn about a release more than 200 days past its quarter end. This is a
local check allowing time for publication. Check each table independently
against the release quarter and the selected period.

The workbook displays month and year. Some sheets store the first day
of that month and others its last day. Use the calendar quarter end.
Check the column labels and numeric cell formats. The million-dollar
columns display scaled figures using two trailing commas in Excel. The
stored numbers are dollars. Read the cached values without evaluating
formulas. Only the overall median is published in its table.

Optional Compliance values are stored as fractions. Return the displayed
percentage to one decimal place. Overdue repayments detail displays billions
using three trailing commas. Read stored dollars and keep penalties and
interest together. Compare the three reported sums with the overdue table.
The detail sheet also has component differences in June 2024.

The [borrower](https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/statistics-on-student-loan-borrowers),
[balance](https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/statistics-on-student-loan-balances)
and [repayment](https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/statistics-on-student-loan-repayments)
summaries round figures. The [overdue summary](https://www.ird.govt.nz/about-us/tax-statistics/statistics-on-the-student-loan-scheme/statistics-on-overdue-student-loan-repayments)
may cover an earlier quarter. Use the period on the workbook.

The September 2026 edition has totals differing from components in
September and December 2023 and March 2024. The trimmed workbook fixture
includes both optional sheets and keeps relevant headings, cell formats, values for March 2024 and September
2026, and the XML references needed by the parser. Other sheets,
unrelated cells and presentation details were removed. Crown copyright
© Inland Revenue, CC BY 4.0 with exclusions.
