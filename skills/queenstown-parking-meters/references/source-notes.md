# Source notes

- Primary owner: Queenstown Lakes District Council
- Primary source: https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/AWM_Parking_Meters/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [QLDC parking map](https://www.qldc.govt.nz/parking) uses the AWM
Parking Meters point layer. The service labels tariff as Tariff per hour.
The council describes a 24-hour sync from RAMM. Its latest edit may
precede a sync. Reject future edits beyond five minutes and edits more
than 120 days old as a conservative local guard, not a council update rule.
Keep the optional source change date as published without inferring its
time zone. ArcGIS edit milliseconds are converted to UTC.

Check the complete object ID set against one bounded WGS84 response.
Reject transfer limits, duplicates or missing features before filtering.
The fixture contains four trimmed council records including a removed
meter and a car park with identical time endpoints. © Queenstown Lakes
District Council, CC BY 4.0. The robots.txt URL returned HTTP 403 while
public layer queries worked.
