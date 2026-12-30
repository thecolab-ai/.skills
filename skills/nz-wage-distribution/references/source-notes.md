# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/wage-salary-distributions/wage-and-salary-statistics-datasets
- Data licence: Crown copyright © Inland Revenue, CC BY 4.0 with exclusions.
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Follow the single XLSX link from the annual dataset page. Check its
announced year against the last year in the table and warn about releases
over 600 days past that March end to allow for annual reporting lag.
[Robots](https://www.ird.govt.nz/robots.txt) permits these public paths.

On the third tab, each block starts with a wage income label column, then
pairs of counts and NZD millions. Read the correct block through its own
open-ended band and Total. The groups start in 2001, 2009 and 2019 in the
August 2026 file. Use the actual band labels even where the block heading
says bands to $300,000 and rows extend further. Read cached values only.
Amounts in millions are rounded to eight decimals to remove spreadsheet
floating-point noise. Check each published total without altering it.
Missing or unreadable pairs are counted and skipped. In the 2022 release
column the published income total exceeds the sum of bands by NZD 0.2 million.

The Decile and Top 10% blocks for March 2019 onwards carry separate year
headers, including R for revised years. Check both headers and read the
published boundaries and group incomes directly. The quantiles fixture
retains these blocks, annual headings and totals from the August 2026 file.

The notes include PAYE share income and Paid Parental Leave. Exclusions
include NZ Super, taxable welfare benefits, student allowances, earnings-related
ACC payments and shareholder-employee salaries without PAYE. The August 2026
listing describes revisions from 2023 to 2025, while the workbook notes
include 2022 too. Use the current workbook for historical lookups.

The fixtures trim the listing and the table XML. The offline test packs
a two-year example with shortened blocks and synthetic amounts around a
real first band. Invalid filters exit 2, access limits 4, connection failures
5 and unverified releases or workbook layouts 6.

For complete groups, compare the ten decile incomes with the annual total
and percentiles 91–100 with decile 10. Allow NZD 1 for small differences
in stored sums. Flag larger differences and keep the published values.
In the August 2026 workbook the decile check flags March 2019–2022,
and the top percentile check flags 2021 and 2022. Rounding may contribute.
