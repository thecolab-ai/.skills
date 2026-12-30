# Collection zone service

- Authentication: none
- Last verified: 2026-12-27
- Source: https://services2.arcgis.com/PovBcp8J7VQYyDEI/arcgis/rest/services/WASTE_COLLECTIONZONE_PLY/FeatureServer/0
- Calendar: https://www.maribyrnong.vic.gov.au/Residents/Bins-and-recycling/Bin-Calendars

Read editingInfo.dataLastEditDate in epoch milliseconds and report it in
UTC. This is the data edit time. It cannot date individual schedules.
Reject future dates and warn on layer edits older than 366 days.

Use point intersection or exact CollectionZone_Ref. Compare the count and
the attributes response for the same query. There are ten possible zone
references. Redirects, transfer limits, duplicate IDs, mismatched zones,
count conflicts and wholly unreadable selections fail. Individual invalid
schedules are identified by zone, object ID or row position.

`Generalwaste_Frequency`, `Recycle_Frequency` and `GreenWaste_Frequency`
give intervals in days. Null means unknown. The council’s
[collection guide](https://www.maribyrnong.vic.gov.au/files/assets/public/v/1/infrastructure-services/environment/recycling-calendar-folded-card-june-2019.pdf)
corroborates the weekly and fortnightly intervals. Use the layer values
for each zone. No pagination or date projection.
ArcGIS robots.txt returned HTTP 403 when checked.

The fixture keeps just the zone references, object IDs, intervals and day labels
from two records. Combining them in the boundary test is synthetic.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.
