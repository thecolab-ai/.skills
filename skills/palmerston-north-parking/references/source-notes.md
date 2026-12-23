# Source notes

- Primary owner: Palmerston North City Council
- Primary source: https://geosite.pncc.govt.nz/arcgis/rest/services/Public/WEB_Parking/MapServer
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: geosite.pncc.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [council parking page](https://www.pncc.govt.nz/Services/Parking/Parking-in-Palmerston-North)
links to web map 5041cb1479f6411f908f9d75e9376c69. Its public WEB_Parking
MapServer layers have these council item records with the reuse terms.

- 1 [Mobility parking](https://www.arcgis.com/home/item.html?id=f56b685213684fc296121cc174273739)
- 3 [Taxi stands](https://www.arcgis.com/home/item.html?id=13cb6aed00ff49268ac1effbafb98a3b)
- 4 [Motorcycle parks](https://www.arcgis.com/home/item.html?id=2971f1e9c8c94a11b07f60b6b342ace8)
- 6 [Loading zones](https://www.arcgis.com/home/item.html?id=82a97774d50d4f32bd4f86a653dc3564)
- 8 [Parking bay restrictions](https://www.arcgis.com/home/item.html?id=7352dd0512004873bac71fb827b3076f)

Each query reads the count then one GeoJSON page, rejecting mismatches, duplicates
or transfer limits. The service caps pages at 1000 features. No observation date
or refresh interval is exposed. ArcGIS item changes do not date the underlying bays.
No latest_data value can be established. The CLI normalises column names and
trims label whitespace. Fixtures contain one council feature from each of layers
1 and 8, trimmed from the 23 December 2026 responses under CC BY 4.0.
