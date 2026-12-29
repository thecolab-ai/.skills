# Source notes

- Primary owner: Australian Government Department of the Treasury
- Primary source: https://budget.gov.au/content/bp1/index.htm
- Data licence: CC BY 4.0 with exceptions (see SKILL.md), © Commonwealth of Australia
- Declared outbound hosts: budget.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Verify the budget title and the matching Statement 5 link. Tables 1 (cash)
and 3 (accrual) cover 2005–06 to 2029–30 in AUD millions. Tables 2 (cash)
and 4 (accrual) publish percentages of GDP by year from 1978–79 and 1999–00
respectively. Both run to 2029–30. Estimates begin in 2025–26 in all four.

Require continuous years, estimate markers, units and ordered categories.
Check totals against tax and non-tax subtotals when all three are present.
Allow rounding differences up to AUD 1 million or 0.1 percentage point of GDP.
Skip invalid values in the requested year.
An unreadable sole match is an error. Fixtures keep six years per CSV.
Invalid filters and missing years exit 2, missing Sydney zone data 3,
access limits 4, network failures 5 and changed structures 6.
