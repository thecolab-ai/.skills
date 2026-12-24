# NSW Spatial Services

- Primary source: https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/EDP/Administrative_Boundaries/MapServer/2
- Authentication: none
- Last verified: 2026-12-23

Query layer 2 with esriSpatialRelIntersects in EPSG:4326. Verify all IDs
against an independent returnIdsOnly query. A null objectIds value must
agree with an empty feature collection. LASTUPDATE is an ArcGIS timestamp
in Unix milliseconds. The service supplies dates per feature.

Fixture selects two attribute records from a Sydney Harbour rectangle.
NSW Spatial Services, Creative Commons Attribution. Layer © Land and
Property Information 2015. Test geometry is synthetic.
