# Source notes

- Primary owner: Australian Prudential Regulation Authority
- Primary source: https://www.apra.gov.au/cppp-product-performance
- Data licence: APRA CC BY 4.0 with exceptions
- Declared outbound hosts: www.apra.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The annual Comprehensive Product Performance Package has a separate MySuper
workbook. Use its MySuper Products sheet, with the date printed over both
returns and costs. The 2026 edition covers 30 June 2026 and was published
28 August 2026. Definitions come from Metric Definitions and the column labels.
The workbook disclaimer attributes the 2026 data to © Australian Prudential
Regulation Authority 2026. See [APRA terms](https://www.apra.gov.au/copyright).

Verify the release link, year and publication date. Read only shared strings
and sheet 8. Require matching columns, contiguous sort IDs, lifecycle parents
with stages, and the footer. Omit lifecycle summary rows without measures.
Check that administration does not exceed total. Reject a changed scale or
more precision than two percentage decimals, allowing for Excel float storage.
The 400-day age flag is a local check for missed annual releases.

Fixtures trim the download tile and worksheet cells, normalise spaces and
renumber the sample rows and sort IDs. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for fixtures and a live lookup. Exit 2 indicates
bad input or no match, 3 missing time zone data, 4 blocked or rate limited,
5 network error and 6 changed or incomplete data.
