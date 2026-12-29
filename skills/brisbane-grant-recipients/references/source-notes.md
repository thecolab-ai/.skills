# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/grants-recipients
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27
The council publishes an annual historical register. Read the metadata
and complete comma-delimited CSV export before filtering. Require the
published header and agreement with records_count. Withhold records
with missing or repeated indices, malformed columns or invalid required
fields. Report their indices or record positions. A complete register
must reach the June coverage year. If skipped records leave only earlier
rounds, return verified matches with a warning about the missing round.

Use council custom fields for update date, coverage end and update due.
A past due date or age over 366 days triggers a warning. A historical
round can remain useful after this date. The fixture trims the metadata
and CSV to two public organisation grants, adjusting the record count,
coverage and removing ABNs. © Brisbane City Council 2026, CC BY 4.0.

[robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows automated access to `/api/`, covering both the dataset metadata
and CSV export. Check that your use is allowed.
