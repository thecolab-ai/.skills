# Source notes

- Primary owner: Liquor Control Victoria
- Primary source: https://www.vic.gov.au/victorian-liquor-licences-location
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The report page lists monthly Excel downloads newest first. The CLI checks
the latest labelled dates at the top of the list and waits two seconds before
the workbook request. File names vary. The as-of date printed on the sheet
must match the listing and be at most 62 days old in Melbourne. A future
report or an unrecognised format fails closed. Retrieval time is UTC.

The 30 November 2026 XLSX uses inline strings including the licence numbers.
`scripts/cli.py` reads one sheet in row order through the final empty row.
The column headings and unique numbers are checked even after the output
limit is reached. The list supplies no independent total. One complete
workbook has no API pagination. Download and sheet limits are 10 MB and
70 MB respectively.

`scripts/provenance.py` provides JSON metadata. Invalid filters and no match
exit 2, missing time zone 3, blocked requests 4, network failures 5 and
invalid reports 6. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for one live lookup. The fixtures in `tests/fixtures/`
retain two public download links and three rows from the November report.
