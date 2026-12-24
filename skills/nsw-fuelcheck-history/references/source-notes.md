# Source notes

- Primary owner: NSW Fair Trading
- Primary source: https://www.data.nsw.gov.au/data/dataset/fuel-check
- Data licence: Creative Commons Attribution Share-Alike
- Declared outbound hosts: www.data.nsw.gov.au,data.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Find the unique XLSX named FuelCheck Price History for the month via
the package_show API. Some XLSX releases (March and July 2025) have a blank
format. Accept blank or Excel XLSX labels only with a validated .xlsx link.
Reject explicit CSV labels even on .xlsx links. Validate the download against the catalogue byte
count and the sheet against its row and column dimensions. Look for
the eight named columns in the first five rows. Only the FC-R07 title,
run time and blank rows may precede the header. Each subsequent row is
one price update. The run time is separate from the update timestamps. PriceUpdatedDate uses the Excel 1900 system with
fractional days. Times are rounded to the nearest second.

workbook_updates counts all data rows before filtering. returned counts
the readable matches. paging_complete means the whole workbook was scanned.
A partial result lists the worksheet rows skipped for unreadable station,
date or price data, including rows where a missing filter value could hide
a match. Definite non-matches do not count as skipped. Unsupported months
and empty selections exit 2, blocks 4 and network failures 5. Changed
layouts, incomplete files and selections with only unreadable candidates
exit 6.

Data NSW’s robots.txt excludes named crawlers including GPTBot, limits use to reference and disallows training.
