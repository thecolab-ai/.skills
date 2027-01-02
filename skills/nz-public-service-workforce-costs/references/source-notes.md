# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/data/workforce-data/remuneration-pay/workforce-costs
- Data licence: CC BY 4.0 (https://www.publicservice.govt.nz/terms-and-conditions-copyright)
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: public-download (five CSV files and one table on the page)
- Authentication: none
- Last verified: 2026-12-30 (June years 2000 to 2026)

## Files

Links are read from the page each time, because the folder name changes with each release. There is no `robots.txt` (404).

| File | Holds |
|---|---|
| Redundancy-by-agency.csv | 962 counts by department; "Public Service" is the total |
| PerfPay-Super-Redun.csv | one row a year; shares are fractions, shown here as percent |
| Total-Salary-Cost.csv | one row a year, 2000 on |
| Total-Salary-Cost-by-Ocppn.csv | 11 occupation groups, 2007 on |
| 100k-plus.csv | bands for two financial years |

The Crown spending table is on the page itself. Its figures come from the Treasury's Financial Statements.

The $100,000 file covers departments, departmental agencies, the Controller and Auditor-General, the Office of the Clerk,
the Ombudsmen, the Parliamentary Service, the Parliamentary Counsel Office and the Parliamentary Commissioner for the
Environment.

## Checked on 30 December 2026

- Every row of every file reads. One count is blank: Cities, Environment, Regions and Transport in 2026.
- Department counts add up to the total in all years but 2005, 2010 and 2012, where the file is 1, 1 and 3 short.
- Occupation costs add up to the total to within $200.
- The page's text gives the same 2026 figures: 597 redundancies, 86 at Social Development, 68 at Conservation, $61,100 on
  average, $36.5 million in all, 173 people given performance pay, 31,668 paid over $100,000.

## Tests

The CSV fixtures are cut from the live files. `page.html` holds the live file links and the Crown spending table.
