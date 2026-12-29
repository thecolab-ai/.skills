# Council inventory checks

- Authentication: none
- Last verified: 2026-12-27

Read [racks](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bicycle-racks)
or [repair stations](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bike-repair-stations)
then append `/exports/json?limit=-1` for all rows. The export must match the
metadata count. Duplicate object IDs and unreadable rows are skipped and
flagged. Object IDs are specific to one inventory snapshot.

Suburb matching expands Mt to Mount and groups St. Lucia with St Lucia.
The rack register also uses Grennslopes, Upper Mount Gravat, Michelton,
Tenneriffe, Stone Corner, Yeerongapilly and Doonlandella. Searches include
these when given Greenslopes, Upper Mount Gravatt, Mitchelton, Teneriffe,
Stones Corner, Yeerongpilly and Doolandella respectively. These aliases
match labels only. They do not establish which side of a boundary a point lies on.

Use the portal geometry for map searches. Its point must agree with
`geo_point_2d`. As a check on separate latitude and longitude columns, the
CLI flags differences exceeding 0.0002 degrees on either axis. This threshold
allows small rounding differences and makes no guarantee of map accuracy.

Racks update twice a year and repairs every two years according to the
metadata. Warn after the published due date or when the snapshot exceeds
220 or 760 days respectively. Exit 2 for no match or invalid input, 4 for
blocked or rate limited, 5 for unavailable and 6 for unverifiable data.

The fixture contains excerpts of both exports, © Brisbane City Council 2026
under CC BY 4.0. These include racks sharing a street address, a missing
rack type and conflicts between map geometry and other coordinates.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
