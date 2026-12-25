# Source notes

- Source: https://www.data.act.gov.au/d/h4vn-y97q
- Authentication: none
- Last verified: 2026-12-23

[Portal metadata](https://www.data.act.gov.au/api/views/h4vn-y97q) defines the emission bands and explains suppression.
The fixture is a selection of public groups dated 1 December 2026, including blank models.

The CLI requests the count and snapshot date range, then one bounded Socrata download ordered by row ID.
It requires a single date, a matching row count and at most 20,000 groups. Retrieval time is UTC.
Snapshots older than 62 days are marked stale as a local freshness check.

JSON reports total source groups and returned groups. Paging completeness covers the published download.
Results are always partial due to suppression. Invalid and repeated groups are excluded and listed by
position and reason in skipped. Rely only on the returned rows.

Invalid filter, or no match in a populated snapshot, exits 2. An empty snapshot exits 6, even
with a matching zero count, because the portal has answered that way for a populated table. A missing time zone exits 3, blocked or rate limited 4,
network failure 5, unverifiable table or no verifiable match in damaged data 6.

The ACT data portal’s robots.txt asks for one second between requests.
