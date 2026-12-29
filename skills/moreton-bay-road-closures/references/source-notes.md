# Source notes

- Primary owner: City of Moreton Bay
- Primary source: https://services-ap1.arcgis.com/152ojN3Ts9H3cdtl/arcgis/rest/services/RoadClosureProdView/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services-ap1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The council updates this layer frequently in major weather events and
as needed at other times. Read the ArcGIS point count and one WGS84
query. Check count, unique OBJECTID, fields and transfer limit before
filtering locally. ID is a nonunique reference. Reject oversized layers
above 2000 and truncation. Skip points with invalid or future updates.
LOCATION can include a crossing even when DESCRIPTION is blank.
Source UPDATETIME uses UTC
milliseconds. No timestamp means unknown age and freshness. Stored
closure reasons can refer to an earlier event.

The fixture keeps five points, including three on one road and one with
no date. The layer and CC BY terms were accessible. The service host
returned 403 for robots.txt so crawler directives are unknown.
