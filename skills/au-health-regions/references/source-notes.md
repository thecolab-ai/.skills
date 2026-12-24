# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Modified_Monash_Model_2023/FeatureServer/0
- Data licence: CC BY 4.0 (MMM and PHN), CC BY 2.5 Australia (GP catchments)
- Declared outbound hosts: services5.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use layer 0 of each departmental ArcGIS feature service. The other layers are
https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/GP_Catchments_2023/FeatureServer/0
and https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Primary_Health_Networks/FeatureServer/0.
Check the public item, licence and service URL. The item snippet gives
latest_data as a publication month. It differs from the classification
vintage and service modification date. No regular update cadence assumed.

Send inSR 4326 and esriSpatialRelIntersects for the same point or envelope
on both the IDs and attributes queries. ArcGIS handles transformation to the
source datum. Reject paginated, truncated or inconsistent results. A matching
empty ID list and empty feature array can lack field metadata. Skip isolated
invalid code or name pairs and report partial results. The fixture trims a
Darwin box for MMM and a Darwin point for GP and PHN, plus an offshore miss.
