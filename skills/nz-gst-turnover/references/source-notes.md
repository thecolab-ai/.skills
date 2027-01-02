# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/net-inland-revenue-gst-statistics/net-inland-revenue-gst-statistics-datasets
- Data licence: CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Page: "Net Inland Revenue GST statistics datasets", which links one workbook,
  `net-ird-gst-statistics-2026.xlsx` on 30 December 2026. The skill follows the page's
  link, because the name changes with each edition. The link's `modified=` stamp (UTC)
  gives `released`.
- Licence: CC BY 4.0, https://www.ird.govt.nz/about-us/tax-statistics/licensing.
  `robots.txt` does not bar these paths.
- The research for this skill used Figure.NZ's copy, which ends at March 2024. Inland
  Revenue's own file runs to March 2026 and is used instead.
- Checked against Inland Revenue's web page for 2026: $29,808 million of net GST and
  681,343 filers.

## Layout

Sheet "Table - GST statistics" has two blocks, "Number of GST Filers by Turnover Band" and
"Net Inland Revenue GST by Turnover Band ($M)". In each:

- a row marks columns `R` (revised) or `New`;
- the header uses 1 March to label each March. The explanatory notes give 31 March as the year end;
- eleven bands and a Total follow. The first band is the number 0: no turnover.

Every column must add up to its total, or the answer is refused. The hidden sheet of chart
data, which joins bands together, is not used.

## From the explanatory notes in the workbook

- "GST collected on imports by the New Zealand Customs Service is not included in these
  statistics. Payment of GST to the New Zealand Customs Service creates an input tax credit
  which reduces net Inland Revenue GST to the extent that an input tax credit is claimed."
- Turnover is "the sum of GST-inclusive gross sales in the year ended 31 March".
- "Customers with no turnover returned to Inland Revenue are either not trading or have input
  credits but not output tax to be declared to Inland Revenue in that year."
