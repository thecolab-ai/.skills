# Source notes

- Primary owner: Clean Energy Regulator
- Primary source: https://cer.gov.au/schemes/renewable-energy-target/small-scale-renewable-energy-scheme/small-scale-technology-certificates/create-small-scale-technology-certificates
- Data licence: Clean Energy Regulator material CC BY 4.0 with exclusions. Third-party rights reserved.
- Declared outbound hosts: cer.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the document page for [PV modules](https://cer.gov.au/document_page/cec-approved-pv-modules),
[inverters](https://cer.gov.au/document_page/cec-approved-inverters)
or [solar batteries](https://cer.gov.au/document_page/cec-approved-solar-batteries).
Select its CSV download. Check the published KB size against the bytes read
(1024 bytes per KB, rounded to two decimals), final newline, full schema,
dates and duplicate records. The pages do not give independent row counts.

`latest_data` is the document page's Last updated date. Check against
Australia/Sydney local date, accounting for daylight saving. Reject future
dates and flag ages over 45 days as a client freshness limit. Individual product
dates are separate. No fixed publication schedule is assumed.

Download one complete file before local model filtering. Preserve CSV
headers as keys and values as strings. `file_rows` counts all records.
`skipped_rows` identifies individual invalid records and exact repeats by
model and one-based data row. Distinct periods are retained. The `partial`
flag covers both skipped records and paging. Unreadable CSV structure,
a changed header or a file with only invalid records is an error.
`total` counts readable matches and `returned` counts this page of up to 25.
A missing model means unknown. Results cannot establish delisting status.
JSON uses `scripts/provenance.py`. Use `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for one live file. Tests scale the displayed
KB amounts for trimmed CSVs.

CER robots.txt excludes search URLs. These lookups read published data directly.
