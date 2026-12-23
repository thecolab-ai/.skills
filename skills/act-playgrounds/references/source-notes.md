# ACT playground point layer

- Authentication: none
- Last verified: 2026-12-23
- [ArcGIS layer](https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/ACTGOV_Playground_Assets_Point/FeatureServer/0)

The service reports a count before the feature query. A different returned
count, duplicate asset IDs, transfer limit flag or layer above the 2,000
record limit fails the request. Filtering and paging happen locally.
Coordinates use outSR=4326. WGS84 points do not describe boundaries.

latest_data is editingInfo.dataLastEditDate. A layer last edited more than
366 days ago fails a client freshness check. Individual LAST_EDITED_DATE
values are separate and may be much older. Both are converted from epoch
milliseconds to UTC. retrieved_at is the UTC fetch time.

Exit 2 covers no matches, bad filters and out-of-range offsets. Exit 4
means blocked or rate limited, 5 a network outage and 6 changed, stale or
incomplete data. robots.txt returned HTTP 403 when checked.

Fixture excerpt from ACTGOV Playground Assets Point from ACTmapi
© Australian Capital Territory, CC BY 4.0. Two points and selected fields.
[Terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions).
