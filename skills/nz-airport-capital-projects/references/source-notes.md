# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/regulated-industries/airports/regulated-airports-performance-and-data/information-disclosed-by-airports/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Discovery

The index page links one consolidated workbook, "Regulated airports information
disclosure database to <month year>", and older compendiums that are ignored. The
newest month in the file name wins. robots.txt excludes only /admin, /dev and error pages.

## Workbook (version 1.6, 7 May 2026)

Sheets: Cover, Description, Versions, Database. `Database` has 66,561 rows and 13
named columns; columns are found by name. Dates are Excel day numbers.

- Actual against forecast: section `6a: Actual to Forecast Expenditure`, category
  `Capital projects`. "Actual or forecast" says `Actual` on every row; the
  sub-category is what tells forecast, actual and variance apart.
- Forward forecasts: section `18(x)` or `18(xi)`, "Forecast Capital Expenditure".
  Recent releases mislabel the category as "Forecast operational expenditure", and
  `18(x)` is a different table (assets held for future use) in them, so the section
  text decides.
- The purpose block (capacity growth, renewal, total) comes first by schedule
  reference, then the projects. The two totals differ for Wellington 2024.
- A row with sub-category `Total` is the multi-year sum, dated with the last (or first)
  period of the disclosure.
- The 2017 disclosures list that sum as an eleventh year without the `Total` label. It is
  recognised by the total line, whose last value equals the sum of the others. With that
  done, the published total of all 217 forecast lines equals the sum of their years.
- **Dates.** Schedule 6a repeats each year's forecast next to the actual. Matching lines by
  name and amount shows that the forward schedule is dated one year early for Auckland
  2007 to 2017, Christchurch 2008 to 2017 and Wellington 2007 and 2012, one year late for
  Auckland and Christchurch 2023, and correctly for Wellington 2015, 2019 and 2024. The
  shift is worked out at run time from at least 3 matches that agree 80% of the time.
- Unused lines of the form have no name, or "-", and no value. They are dropped.
  Any other row that cannot be read is counted in `meta.skipped` when it could belong
  to the answer.

All 757 project line groups to June 2025 parse: 710 project lines, the published total
lines and unused form lines. The Commission does not guarantee the database is free of
errors, and it leaves out the airports' commentary, which is in their own disclosures.
