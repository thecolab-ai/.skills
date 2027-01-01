# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EP513TAwithDetails/FeatureServer/73
- Data licence: No licence stated on the ArcGIS item.
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the [item description](https://www.arcgis.com/home/item.html?id=4af2256cd32b41e89a2cb1abc8908ede)
for units and the comparison baseline. This is a fixed historical edition.
Read the layer edit timestamp and request seven tabular columns without
geometry. Include the source's rank_del_km unchanged. If the reply omits
this field, retain verified delay measures and flag the missing rank.
Reject a transfer
limit, wrong row count or repeated identifiers. Skip and identify isolated
damaged rows, including wrong years or invalid values. A filter with no
verified matches on partial data gives exit 6.
Kawerau District and Chatham Islands Territory had no values when checked.
The fixture uses the trimmed response structure with synthetic numbers.
The service robots.txt returned HTTP 403 while the public data worked.
