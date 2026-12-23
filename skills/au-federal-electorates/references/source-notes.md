# Source notes

- Primary owner: Australian Electoral Commission via Digital Atlas of Australia
- Primary source: https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/Federal_Electoral_Boundaries_2025/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services-ap1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Digital Atlas publishes the AEC Federal Electoral Divisions (March 2025)
layer through ArcGIS. This is a fixed election edition with 150 divisions.
The edition month comes from the layer name. No later edit or retrieval
timestamp updates the boundary vintage.

The CLI verifies the service item and layer, counts spatial intersections
and runs the same query for fields or full shapes. Each response is capped
at 8 MB. Incomplete results, duplicate IDs, unknown editions, a missing
area or invalid rings fail with exit 6. Blocks return 4, network and
download failures 5. The layer has no state field. e_div_numb repeats
across the country and is not used as a national ID.

Fixtures trim layer metadata, count and Sydney attributes. The GeoJSON
sample retains one small component of Sydney's multipolygon for parser
checks only. © Commonwealth of Australia (Australian Electoral Commission)
2025, CC BY 4.0.
