# Source notes

- Primary owner: The New Zealand Institute for Bioeconomy Science Limited and the Ministry of Health (New Zealand)
- Primary source: https://www.foodcomposition.co.nz/foodfiles/concise-tables
- Data licence: FOODfiles™ terms at https://www.foodcomposition.co.nz/terms
- Declared outbound hosts: www.foodcomposition.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The publisher links a fixed [14th edition XLSX](https://www.foodcomposition.co.nz/downloads/concise-14-edition.xlsx).
The year in `latest_data` is the edition year. No update schedule is assumed.
Each invocation reads this file once and checks its SHA-256 before unpacking.
Any change requires rechecking the layout, row identifiers, units and food
count. The smoke check verifies the entire sheet. No workbook is cached.

Read sheet 1 by cell reference. Rows 1 and 3 supply labels and units.
Columns D through AK sometimes skip cells. Each 100 g row starts a food.
Rows 2160 and 2671 lack FoodIDs. Row 2675 repeats the ID from row 2673
for a measure. Do not infer mass from text in parentheses. The sheet has
2,854 measures including 100 g rows. The difference from the landing page
counts is unexplained. No other worksheets or later databases are combined.

The fixture uses trimmed worksheet coordinates with synthetic values.
Exit 2 indicates invalid input or no match, 4 blocked or rate limited,
5 network error and 6 changed or incomplete file.
