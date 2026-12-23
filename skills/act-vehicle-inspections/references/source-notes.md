# Source notes

- Primary owner: Access Canberra
- Primary source: https://www.data.act.gov.au/resource/urej-vanz.json
- Data licence: © Australian Capital Territory. Creative Commons Attribution 4.0 International.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://www.data.act.gov.au/api/views/urej-vanz.json)
gives the licence, monthly cadence, column counts and `rowsUpdatedAt`.
Reject data over 45 days old or over five minutes ahead. A bounded request
asks for up to 501 rows with their individual update times. The expected
count must be 1–500. An exact match, unique station/address pairs and
valid map fields are required before filtering. The verification sample
had 108 records in both JSON and CSV. Blank phones remain null.

The source location fields agree with the separate coordinates but some
points appear inconsistent with their suburb, including a Charnwood
listing. Coordinates are passed through as supplied. No geocoding.

JSON uses `meta` and `results`. GeoJSON uses `features` with the same
metadata. `paging_complete` covers the checked directory. `directory_total`
counts all stations before filtering and `matched` counts all results.
The source update describes a dataset refresh. It does not confirm that
a business is currently trading.

Exit codes are 2 for invalid input or no match, 4 for blocks or throttling,
5 for upstream failure and 6 for unverifiable data. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live lookup. Fixtures are Access Canberra extracts, © Australian Capital
Territory, CC BY 4.0, trimmed to four businesses with phone numbers
removed and metadata counts adjusted.
