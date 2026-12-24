# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://data.gov.au/data/dataset/faea4485-f407-457d-97f8-3f0822ccd654/resource/3286e287-ee87-4be4-87b2-56c5c6602009/download/ts24individual15occupationsex.xlsx
- Data licence: CC BY 2.5 Australia https://data.gov.au/data/dataset/taxation-statistics-2023-24
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the Notes and Table 15A worksheets. Verify the edition, coverage
notes, sheet dimensions, consecutive rows, headers and units. Use the
occupation column directly. Its unit group can differ from the first
four digits. Ignore the blank occupation group in searches. Preserve
published totals even where no breakdown is available.

The fixture selects Notes entries and four occupation groups, retaining
Excel precision. Contract checks cover missing sex rows, column swaps,
incomplete sheets and a second result page. Exit 2 means invalid input,
absent data or an offset outside the matches. Exit 4 indicates refusal
or throttling, 5 a fetch error and 6 an unverifiable workbook.
