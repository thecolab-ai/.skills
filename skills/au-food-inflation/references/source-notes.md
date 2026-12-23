# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release
- Data licence: CC BY 4.0, with ABS exceptions
- Declared outbound hosts: www.abs.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The latest CPI page supplies the observation month, publication date, next
release date and Table 3 workbook (640103.xlsx). Reject a release dated in
the future, past the stated next release day or over 90 days from the start
of the reference month. On release day, check the published month.

Data1 and Data2 contain the annual and monthly percentage changes. Select
the contiguous food series from Food and non-alcoholic beverages up to
but excluding Alcohol and tobacco. Verify both sets contain 33 categories
and label each pair by its series IDs. Rows 2–5 must identify original
monthly percentage data. Row 8 and the last observation must both refer
to the release month in the Excel 1900 date system.

The offline fixture contains selected cells from the ABS October 2026
Table 3 workbook, converted to JSON. It omits unrelated series, earlier
observations and formatting. Source © Commonwealth of Australia, ABS,
[Table 3](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/oct-2026/640103.xlsx),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
