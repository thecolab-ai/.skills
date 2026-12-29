# Source notes

- Primary owner: Wine Australia
- Primary source: https://www.wineaustralia.com/insights/national-vintage-report
- Data licence: Wine Australia personal non-commercial use subject to terms
- Declared outbound hosts: www.wineaustralia.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the public Price Dispersion Report XLSX linked from the annual
vintage page. No login, cache or pagination. Use the visible Data worksheet
for all vintages. Summary sheets can be filtered to one selection.
Check the published vintage range, data extent, headers and row references
before matching region and variety. Skip duplicate or inconsistent bands
and identify affected worksheet rows and readable combination labels. Skipped counts apply to the entire
workbook. Unreliable counts apply to the selected rows.

Prefer an exact variety within that region and year. Otherwise match a
whole name in a slash-separated category. Pinot Gris/Grigio shares the
Pinot prefix. Do not combine categories or carry names across years.

The band prefix gives the workbook's category number. Prices and bounds
are AUD per tonne. Preserve the published average, checking it against
quantity and purchase value with a small allowance for rounding. Text
output uses 12 significant digits. No estimates for absent bands.
Use the Adelaide calendar year, including daylight saving, to flag a
workbook as stale if its last vintage predates the previous calendar year.
The fixture uses the report link and column labels with fictional purchases.
