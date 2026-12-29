# DAFF livestock exports

- Authentication: none
- Last verified: 2026-12-27
- Source: https://www.agriculture.gov.au/export/controlled-goods/live-animals/live-animal-export-statistics/livestock-exports-by-market

Use the single monthly XLSX linked from the department page. Its date is
in the worksheet disclaimer. The page itself may change later. As-of
dates more than 70 days old are flagged as stale using Canberra local
dates (Australia/Sydney). This is a local check, not a publication deadline.

At verification the workbook covered January 2021 through November 2026.
The parser checks columns C–L against the filter range, requires every
month and validates financial years. It sums head counts after filtering.
Financial year selections use column L. The first and last financial
years may cover only some months. Check `partial_period` before quoting
totals. Duplicate export groups have no reliable quantity, so all rows
in a repeated group are omitted and identified in warnings.

Trimmed link, string values and cells from All Livestock Exports 2021 to
2026, Department of Agriculture, Fisheries and Forestry, Commonwealth of
Australia 2026. [Copyright](https://www.agriculture.gov.au/about/copyright),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The test sheet
retains three January 2021 rows with a shortened filter range. Offline
tests adjust the date labels for that slice.

Warnings name omitted rows. With `meta.partial`, row counts cover readable records only. If an omission could affect the selection, `total_head` is null and the total is unknown.
