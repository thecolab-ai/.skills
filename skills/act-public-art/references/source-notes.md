# Source notes

- Source: https://www.data.act.gov.au/d/a69k-qah8
- Authentication: none
- Last verified: 2026-12-23

The [portal metadata](https://www.data.act.gov.au/api/views/a69k-qah8) gives scope, licence,
column names, update timestamp and record counts. Check the Socrata download ordered by
asset ID against that count and reject inventories exceeding 2,000 rows. The fixture
contains five public records trimmed to the fields used here.

Latest data is the table update. Individual records can be much older. A local
90-day threshold flags stale table updates. Paging completeness covers the published
download. Unreadable records and duplicate IDs are withheld and identified in skipped.
Total counts source rows, returned counts matching verified assets.

Invalid filters, or no match in a populated inventory, exit 2. A verified empty
inventory exits 0 with no results and a note that condition is unknown. Blocked or throttled 4, network failure 5,
changed table, incomplete download or no verifiable match in damaged data 6.

The ACT data portal’s robots.txt asks for one second between requests.
