# Source notes

- Primary owner: Clean Energy Regulator
- Primary source: https://cer.gov.au/markets/reports-and-data/small-scale-installation-postcode-data
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: cer.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Installation downloads](https://cer.gov.au/document_page/sres-postcode-data-installations-2011-to-present-and-totals)
list the two SGU exports. Read the monthly national summary and one complete
CSV without paging. Require the month-end summary to be within 75 days of
the UTC retrieval date and match the last month of the file. The source
reports calendar dates without times. No time zone conversion applies.

The parser checks each postcode total against every monthly column plus
historical counts and reconciles the file to Table 1's national figure.
A mismatch during a release is an error. The source's 0000 row is included
in the reconciliation but unavailable as a geographic query. The CLI
matches literal source codes and does not validate postal boundaries.
`postcode_rows` counts all rows, `returned` counts matches and `complete`
means the file passed these checks. Pending and failed registrations are
excluded from the source.

Fixtures retain the November 2026 totals row and two postcode records per
technology. Tests substitute the sum of those two records for national
totals to exercise reconciliation.
