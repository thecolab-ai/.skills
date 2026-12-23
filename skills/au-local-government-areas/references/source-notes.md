# Australian Statistical Geography Standard Edition 4

- Authentication: none
- Last verified: 2026-12-23
- [ABS LGA layer](https://geo.abs.gov.au/arcgis/rest/services/ASGS2026/LGA/MapServer/0)

latest_data is the fixed 2026 reference year. The CLI queries the detailed
polygon layer. Both spatial filters and output use WKID 4326. Area is copied
from AREA_ALBERS_SQKM. The point fixture contains the Sydney attributes from
ABS, CC BY 4.0. The small test polygon is synthetic.

Two GET requests retrieve a count and all features. The CLI rejects transfer
limits, mismatched totals, duplicate codes and malformed rings. A response
over 8 MB may fail even for one large area. Attribute results omit geometry.
Exit 2 indicates invalid input, no match or too many polygons, 4 blocked
or rate limited, 5 unavailable service and 6 malformed data.
