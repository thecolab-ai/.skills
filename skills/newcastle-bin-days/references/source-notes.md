# Source notes

- Primary owner: City of Newcastle
- Primary source: https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/WasteCollectionDay_GDA2020/FeatureServer/0
- Data licence: Council disclaimer applies. No open licence identified.
- Declared outbound hosts: services-ap1.arcgis.com, newcastle.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The City's [web map](https://www.arcgis.com/home/item.html?id=233e62b9c49b49ac88f69a852c399687)
uses both [Newcastle Addresses](https://www.arcgis.com/home/item.html?id=2211d8dc331f42728bfc5288a0940df2)
and [Waste Collection Day](https://www.arcgis.com/home/item.html?id=5b7489cea525443796974b6dd931871a).
The query checks the address and council exactly after standardising
accents and punctuation. Some source addresses contain abbreviations.
Only a verified empty response allows another spelling, first without
a terminal period on the street type and then with the type expanded.
Every query checks any supplied postcode. The layer also includes nearby
councils. Request WGS84 from the server and intersect the chosen point
upstream with every matching zone. No output geometries or local cache.

The catalogue describes weekly address updates and annual collection
reviews. Report actual layer dataLastEditDate values in UTC, with the
zone edit as latest_data. Warn on revisions over 366 days old. Reject future
revisions, transfer limits and ambiguous address matches. The PNG link comes
from the map. The household page supplies the holiday notice and optional
printable PDF. The PDF filename and visible link text must both match
the map area and weekday. The CLI does not open or date either calendar.
Failure there leaves the zone result partial.

Fixtures trim two City of Newcastle map records. No open licence was
found. Newcastle robots.txt excludes search paths, and ArcGIS returned HTTP 403
for robots.txt. The [Council disclaimer](https://newcastle.nsw.gov.au/disclaimer)
applies. Avoid redistributing addresses.
