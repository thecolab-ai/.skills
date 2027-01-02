# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/dtc/donation-tax-credit-statistics-datasets
- Data licence: CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Page: "Donation tax credit statistics datasets", which links one workbook,
  `2026-donation-tax-credits-statistics.xlsx` on 30 December 2026. The name changes with
  each edition, so the skill follows the page's link. The link's `modified=` stamp (UTC)
  gives `released`.
- Licence: CC BY 4.0, https://www.ird.govt.nz/about-us/tax-statistics/licensing.
  `robots.txt` does not bar these paths.
- The research for this skill used Figure.NZ's copy, which ends at March 2024 in the old
  layout. Inland Revenue's own file runs to March 2025 and is used instead.
- Checked against Inland Revenue's web page for 2025: 350,800 people, an average of $1,019
  and $1,085 million donated.

## Layout

| Command | Sheet | Table title starts |
|---|---|---|
| `totals` | Tables-donation tax credits | Aggregate donation tax credits (March years) |
| `payroll` | Tables-donation tax credits | Donation tax credits claimed via payroll giving |
| `recipients` | Tables-donation tax credits | Donations declared to Inland Revenue by receiving organisation type |
| `income` | Tables-donation by categories | Approved Donation declared to Inland Revenue, by taxable income band |

`totals` takes the amount donated from its own table from 2020. That table is blank before
then, so 2012 to 2019 come from the total column of the table by receiving organisation. The
two agree for every year from 2020 to 2025.

Tables are found by title and columns by heading. `income` has three columns per year under
a merged year heading; it must add up to its Total row, or it is refused.

Not offered:

- "Tables-donation by age": a one-off analysis of medians over 2021 to 2025, not yearly figures.
- "Archived table layouts": credits by old tax bands to 2024. Inland Revenue says no years
  will be added.

## From the explanatory notes in the workbook

- "Individuals have 4 years in which to claim their donation tax credit. Therefore,
  statistics on donation tax credits are revised for the previous 4 years with each release
  of new data. The latest published year is always less complete than the preceding years."
- "Tax credits claimed through payroll giving are not included in the other statistics or
  distributional tables."
- Sample until the 2015 tax year: 10% of IR3 filers and 2% of other taxpayers. "Population
  data has been used from the 2016 tax year onwards."
