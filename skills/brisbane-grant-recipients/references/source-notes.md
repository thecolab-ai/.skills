# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/grants-recipients
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23
The council publishes an annual historical register. Read the metadata
and complete comma-delimited CSV export before filtering. Require the
published columns, a unique index per row, agreement with records_count
and a final funding round matching the June coverage year. Metadata can
change between requests. A mismatch fails the lookup.

Use council custom fields for update date, coverage end and update due.
A past due date or age over 366 days triggers a warning. A historical
round can remain useful after this date. The fixture trims the metadata
and CSV to two public organisation grants, adjusting the record count,
coverage and removing ABNs. © Brisbane City Council 2026, CC BY 4.0.

[robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows automated access to `/api/`, covering both the dataset metadata
and CSV export. Check that your use is allowed.
