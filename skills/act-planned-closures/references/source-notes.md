# Source notes

- Primary owner: Transport Canberra and City Services - Roads ACT
- Primary source: https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/Road_Closures_public_view_HISTORICAL/FeatureServer/0
- Data licence: CC BY-SA 4.0 roads, CC BY 4.0 footpaths
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the JSON Feed links from the ACT live stream catalogue entries.
The road service name includes HISTORICAL but the layer carries plans
with future end dates. The footpath layer uses different start and end
fields. One project can have different affected sections in each feed.
Sites can include locations outside Canberra, such as Wreck Bay.

Fetch the source count and all features in one layer query. Reject
counts over 2000, transfer limits or changed required fields. Withhold all records
sharing a duplicate ID. Report invalid plans by ID or feature position.
Both layers supply `projectTitle`. The previous eight-field response is
also accepted. Missing titles return null. A filter miss on a populated
layer retains the layer count and warnings in JSON metadata.
UTC milliseconds become Canberra times. Roads approval is
distinct from publication or last update. The fixture retains two
records per layer with selected columns and trimmed field definitions.
Project titles in the fixture are synthetic.

The ArcGIS host refused robots.txt with HTTP 403, so its crawler rules are unknown.

For both layers, `where=1%3D0` returned the count and feature replies in `empty.json`. ArcGIS omits the field list and geometry metadata in this case.
