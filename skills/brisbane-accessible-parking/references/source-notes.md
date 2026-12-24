# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/disability-permit-parking-locations/
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the [dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/disability-permit-parking-locations)
and its full `/exports/json` download using two public GETs. No API key
or paging. The export must match the positive catalogue record count.
`latest_data` is Council's last-updated-custom date. The skill rejects
future snapshots, monthly update windows longer than 45 days and data
past update-due-custom, using Brisbane local dates.

Each row must have a unique objectid. On 23 December 2026 the portal had
474 records but 471 distinct asset IDs. Four Wynnum records described the
same sign. The skill groups equivalent records by assetid and fails if
returned sign fields disagree, including location or restriction text.

Fixtures are selected fields and rows from Council's 20 December snapshot,
with the metadata count adjusted to the sample. Brisbane City Council,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Run scripts/test_contract.py offline and scripts/smoke_test.py for those
checks and a live lookup. Invalid filters or no match exit 2, blocked or
rate limited 4, network failure 5, invalid source schema or date 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
