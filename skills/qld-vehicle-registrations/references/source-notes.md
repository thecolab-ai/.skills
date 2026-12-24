# Source notes

- Primary owner: Queensland Department of Transport and Main Roads
- Primary source: https://www.data.qld.gov.au/dataset/vehicle-registration-new-and-transfers-test
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the CKAN package metadata to find File 1 and File 2 for the requested
calendar year. The 2016 release has a different layout and is excluded.
Both 2020 files spell Registration as Regiration. Accept either spelling.
Reject missing, duplicate or extra files. Use datastore_search_sql for
aggregates only. Check each group sum against a window total over the
entire file before adding the groups across files. The 100-group safety
limit is an error if reached.

The source field RECORD_DATE dates the transaction. The first and last
recorded dates describe observed ranges only. The last date across all
groups is latest_data. A span missing January or December is explicitly
partial. There is no inferred zero for an absent date or category.

Files verified to hold no rows exit 0 with no results. Invalid or unavailable
years exit 2, access blocks 4, network failures 5
and schema or reconciliation failures 6.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
