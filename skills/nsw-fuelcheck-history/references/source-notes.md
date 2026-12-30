# Source notes

- Primary owner: NSW Fair Trading
- Primary source: https://www.data.nsw.gov.au/data/dataset/fuel-check
- Data licence: Creative Commons Attribution Share-Alike
- Declared outbound hosts: www.data.nsw.gov.au,data.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the unique FuelCheck Price History or Service Station & Price History
month in package_show. CSV requires both a CSV label and .csv link, the same
eight headings, UTF-8 with optional BOM and YYYY-MM-DD HH:MM:SS timestamps.
CSV record numbers include the header as row one. Some XLSX releases (March and July 2025) have a blank
format. Accept blank or Excel XLSX labels only with a validated .xlsx link.
Reject a CSV label on an .xlsx link. Validate the download against the catalogue byte
count and the sheet against its row and column dimensions. Look for
the eight named columns in the first five rows. Only the FC-R07 or Price History Checks title,
run time and blank rows may precede the header. Each subsequent row is
one price update. The run time is separate from the update timestamps. PriceUpdatedDate uses the Excel 1900 system with
fractional days. Times are rounded to the nearest second.
The older Price History Checks layout uses day/month/year and a 12-hour
clock. Use only explicit vertical merges in columns A to G to associate
station, fuel and timestamp values with later rows. August 2019 merges
G47476:G47477. Each price row is retained, even for identical updates.
Blank unmerged cells stay unknown.

workbook_updates counts all data rows before filtering. returned counts
the readable matches. paging_complete means the whole file was scanned.
A partial result lists the file rows skipped for unreadable station,
date or price data, including rows where a missing filter value could hide
a match. Rows with broken columns are skipped by number. Definite non-matches do not count as skipped. Unsupported months
and unmatched filters in populated sheets exit 2, blocks 4 and network failures 5. Changed
layouts, incomplete files and selections with only unreadable candidates
exit 6.

Data NSW’s robots.txt excludes named crawlers including GPTBot, limits use to reference and disallows training.
