# Source notes

- Primary owner: Transperth, Public Transport Authority of Western Australia
- Primary source: https://www.transperth.wa.gov.au/Service-Updates
- Data licence: No open licence identified.
- Declared outbound hosts: www.transperth.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The single HTML page has two main tables. The sidebar is a short preview.
The linked RSS feeds also return fewer notices. Read every row of both full
tables, reject duplicate links within a table and merge identical entries
across tables by URL. `section_rows` counts before merging, `unique_notices`
after merging and `matched` after the service filter. `paging_complete`
covers the tables only. Retrieval time is UTC.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
checks plus a live request using Python 3. The fixture retains the observed
table structure with synthetic service notices. Blocks return 4, network
errors 5 and changed or incomplete tables 6.
