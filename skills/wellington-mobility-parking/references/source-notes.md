# Source notes

- Primary owner: Wellington City Council
- Primary source: https://gis.wcc.govt.nz/arcgis/rest/services/Transportation/Parking_Spaces/MapServer/4
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.wcc.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [council map](https://www.arcgis.com/home/item.html?id=67ee01ac1597439e84411dcd247285b2)
lists layer 4 for mobility points. Use that single inventory to avoid counting
the same parks again in the polygon layer. WCC describes updates on layout
changes. Neither a refresh schedule nor a current observation time is guaranteed.
The [open data portal](https://data-wcc.opendata.arcgis.com/) warns of Tuesday
maintenance from 5 to 6 pm New Zealand time.

The point query requests WGS84. Two GETs (10 seconds, 2 MB each) compare the
complete object ID list with the features. A transfer limit, missing ID, or
unexpected schema is a failure. The layer had 196 points at verification,
below its 2,000 feature cap. Exit codes are 2 for input, 4 for blocking or
rate limiting, 5 for unavailable and 6 for data validation failure.

WCC's number_of_restrictions sometimes differs from its seven numbered slots.
The parser also preserves a separate set of other-times fields. The parking_status
field is omitted because it cannot establish vacancy. Installation dates use
ArcGIS epoch milliseconds, rendered in UTC. The two trimmed fixture features
are © Wellington City Council, CC BY 4.0, from the layer linked above.
