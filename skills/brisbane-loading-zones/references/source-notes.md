# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/two-minute-passenger-loading-zones
- Data licence: © Brisbane City Council 2025, CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Both datasets use the Brisbane open data portal. The commercial resource
is https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/commercial-vehicle-loading-zones.
Read one metadata record and its complete JSON export. The council
publishes monthly. Use its local last-updated date for `latest_data` and
warn about snapshots past the stated update due date or with update windows over 45 days.

Require the published record count before filtering locally. Within each
export, withhold repeated asset IDs and unreadable signs as partial. Compare
the two restriction columns and check latitude and longitude against the
published point. Preserve temporary, related-sign and multi-sign flags as
supplied. Do not interpret them as a count of bays. The `mixed` field
uses the restriction wording. It is independent of the multi-sign flag.
`parkingrestrictioncode` and `bccallocationcode` are council codes.

The fixture contains selected fields from both council datasets.
Run scripts/test_contract.py offline and scripts/smoke_test.py for live checks.
Exit 2 means invalid input or no match. Exit 4 means blocked or rate limited,
5 a network error and 6 unverifiable data, including an incomplete listing
with no verified match.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
