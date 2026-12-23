# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/business-indicators/counts-australian-businesses-including-entries-and-exits/latest-release
- Data licence: [CC BY 4.0](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
- Declared outbound hosts: www.abs.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The ABS release page has both the initial August date and a release
timestamp for the expanded December data. Use the latter when present
and verify it against Data cube 1 Contents A4 (Canberra time). Check
the title, units, four consecutive years and all groups in Table 1
(industry) or Table 4 (state). Verify movement, components and national
counts. Percentages have one displayed decimal. Unknown groups carry
counts with no rate cells. One workbook, no paging.

The fixture keeps these two tables and the contents date from
8165DC01.xlsx, 18 December 2026. Recreate only the necessary worksheet
cells for offline tests. Checked Table 4 rows 7 and 44 and Table 1 rows
89 and 92 against the live workbook. The annual release schedule was
unknown. Warn from September following the next June end using
Australia/Sydney. No projection into another year.

Exit 2 for bad or absent filters, 3 for missing zone data, 4 for
blocked or limited access, 5 for fetch errors and 6 for changed,
inconsistent or incomplete source data.
