# Source notes

- Primary owner: Logan City Council
- Primary source: https://services5.arcgis.com/ZUCWDRj8F77Xo351/ArcGIS/rest/services/Granicus%20Tables%20v3/FeatureServer/2
- Data licence: Logan City Council copyright, no open licence identified
- Declared outbound hosts: services5.arcgis.com (API), www.logan.qld.gov.au (links only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The impounded animals page identifies the impounded_animals feed.
Council's logan_feeds.js maps it to Granicus Tables v3, table 2.
Use the same kennel_number LIKE '%%' condition and select only the
seven displayed text columns. Sort by parsed impound date, newest first.
Compare all records with an independent count. API paging or changed
columns fail verification. Unreadable records are identified by position
and kennel where available. Dates in the fixture and all animal data
are invented examples in the trimmed ArcGIS response structure.

Use editingInfo.dataLastEditDate in UTC. Reject a future edit and warn on a feed
unchanged for over seven days as a local freshness precaution. This is
unrelated to how long an individual animal may stay. Invalid input or
no match in a complete populated table exits 2. A miss with unreadable records exits 6, access refusals 4, network failures 5 and
unverifiable listings 6.

Council robots.txt does not disallow the listing page. The ArcGIS
host returned 403 for robots.txt. Its public table was accessible.

A verified empty listing exits 0. No impounded animals listed. Check current custody with council.

The empty fixtures come from the same public table with `where=1%3D0`
on 26 December 2026. The count reply contained zero. The query omitted
`fields` and returned the OBJECTID metadata and an empty `features` array.
Require a zero count and empty features. Accept the observed OBJECTID
metadata or the original response with all seven field names.
If both appear, validate both.
