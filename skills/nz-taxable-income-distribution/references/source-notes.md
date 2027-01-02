# Source notes

- Primary owner: Inland Revenue, republished by Figure.NZ
- Primary source: https://figure.nz/table/R9wuqbMnwiIW7PA2
- Original page: https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/income-distribution/tax-on-taxable-income-datasets (answers scripts with a browser check)
- Data licence: CC BY 4.0, stated in the table page's dataset record
- Declared outbound hosts: figure.nz
- Access mode: public-download (Excel workbook)
- Authentication: none
- Last verified: 2026-12-30 (tax years 2001 to 2024)

## How it is found

The table address changes with each release, so Figure.NZ's table search is read first and the newest table titled
"Tax - Income distribution for individuals YYYY" is used. `robots.txt` asks for 5 seconds between requests.

## Workbook

| Sheet | Used by |
|---|---|
| Income tables 2001-24 | `bands`, `percentiles`, `ages`, `years` |
| Age by income band distribution | `age-bands` |

- The income sheet holds four sets of band labels side by side: 2001 to 2009, 2010 to 2018, 2019 on, and Figure.NZ's
  $5,000 bands. Each year is read with the nearest label column on its left.
- Top band: over $250,000 to 2009, over $300,000 to 2018, over $1,000,000 from 2019.
- Labels are given as published, including "$50,000 - $51,000", which repeats an edge. Exactly $50,000 is reported in
  the lower band.
- The grouped age table leaves the "nil" label blank. It is filled from the table beside it.
- Totals differ slightly between sheets (206,040 and 206,020 people under 15) because each is rounded on its own.
- The workbook says figures from the 2016 tax year use the whole population and earlier years a sample. Figure.NZ's
  page still describes a sample.

Checked on 30 December 2026: for all 24 years the bands add up to the published totals within rounding, and all 62
grouped tax figures equal those on Figure.NZ's chart.

## Tests

`income-distribution.xlsx` is cut from the live workbook: a few rows of five years, with formatting removed.
