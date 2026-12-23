# Source notes

- Primary owner: Queensland Fire Department
- Primary source: https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/BOM_Fire_Danger_Ratings_Public_View_/FeatureServer/0/query?where=1%3D1&outFields=*&returnGeometry=false&f=json
- Data licence: Personal or internal non-commercial use only, no redistribution
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The QFD website embeds an ArcGIS experience using the
[public map](https://www.arcgis.com/home/item.html?id=f3fefe922222432eaa19588288672c28).
Its [layer](https://www.arcgis.com/home/item.html?id=500c45d9b22b4e43af8be4432146d746)
identifies Bureau product IDQ13016 and hourly processing. Query attributes
without geometry or a local cache. Require 14 distinct district names and
object IDs (verified by returnCountOnly), matching sets of four consecutive
dates, known labels and no transfer limit. Day1 through Day4 correspond
to Date1 through Date4 in epoch milliseconds, each at AEST midnight.

latest_data is the newest row FMETimeStamp. Reject mixed batches more than
one minute apart, map updates older than two hours or over five minutes
ahead, and date ranges starting outside today or tomorrow local time.

Invalid filters use exit 2, access refusals and rate limits 4, transport
errors 5, stale or malformed forecasts 6. Treat errors as unknown.
The fixture is a synthetic district matching the observed schema.
