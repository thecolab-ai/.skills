# Source notes

- Primary owner: Department of Agriculture, Fisheries and Forestry
- Primary source: https://www.agriculture.gov.au/agriculture-land/farm-food-drought/levies/rates/all-rates-tables
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.agriculture.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Follow the full breakdown DOCX link on each request. The HTML summary can group
products differently. Read only the Word tables and use the file's own modified
timestamp for latest_data in scripts/provenance.py. There is no guaranteed
refresh interval. Keep the table's date qualifiers even if a date has passed.

The document lists one table per sector. Require the complete group sequence,
distinct headings and products per charge, and the final n/a note. Word line
breaks become spaces and superscript digits in units become ² or ³. Each
logical cell maps to one heading even if it spans layout grid lines.
A malformed row is identified by sector and row number in the warning.
Conflicting duplicates are excluded together. With skipped rows, a missed
lookup exits 6 because the requested rate could be unreadable.

scripts/test_contract.py rebuilds small Word tables from trimmed DAFF cells
(© Department of Agriculture, Fisheries and Forestry, CC BY 4.0, October 2026).
scripts/smoke_test.py runs those checks before a live search. Exit 2 indicates
bad input or no match, 4 blocked access, 5 network failure and 6 an incomplete
or changed document.
