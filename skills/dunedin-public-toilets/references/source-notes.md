# Dunedin City Council

- Authentication: none
- Last verified: 2026-12-23
- [Public Toilets, Recreation layer 1](https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Recreation/FeatureServer/1)
- [Copyright and conditions](https://www.dunedin.govt.nz/about-this-site). Acknowledge the source. Accuracy is not guaranteed. The service and layer have blank copyright fields. No usable robots file was returned.

The CLI compares a count with a single GeoJSON query requesting WGS84 points.
Reject layers over the 1,000 record limit, transfer warnings, duplicate IDs and count mismatches.
There is no row update field or stated refresh cadence. No caching.

The fixture contains two trimmed Dunedin City Council records, Anzac Square and Thomas Burns carpark.
ACCESSIBLE_L and ACCESSIBLE_R use the council's exchange labels.
BABY, PARKING, UNISEX and SANITARY_BIN are separate flags.
Null values stay unknown even if TOILETS or FACILITY mentions a feature.
The general nz-arcgis toilets preset lists Wellington. This lookup searches Dunedin by location text and combines amenity flags without requiring layer URLs or SQL.
