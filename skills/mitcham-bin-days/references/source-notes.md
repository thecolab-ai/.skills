# Mitcham collection zones

- Primary owner: City of Mitcham
- Primary source: https://services6.arcgis.com/UphqjK3yJGEvvlyt/arcgis/rest/services/Waste_Collection_Areas/FeatureServer/0
- Data licence: No open licence identified on the [ArcGIS item](https://www.arcgis.com/home/item.html?id=0fa42d0a4fd743ea95b39b1288fdeb1e).
- Declared outbound hosts: services6.arcgis.com, www.arcgis.com, www.mitchamcouncil.sa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The last two hosts supply reference links only. The Council web map exposes domestic waste, recycling and green waste
as separate fields. Check the service item, layer name, geometry type
and editingInfo.dataLastEditDate. Reject future edits and warn for edits over
366 days old. Individual collection labels have no effective dates.

Check the full WGS84 GeoJSON download against the independent object
ID list and reject transfer limits. Test points locally by ray crossing
including holes. Within 0.00000001 degrees of a segment, report a
boundary candidate. This is a numerical tolerance, not survey accuracy.
A shared vertex of Monday and Wednesday produced no server intersection
on verification. Both polygons include the vertex in the download.

The map uses COMMERICAL for commercial waste, HARD_RUBBI for its note
and HARD_RUBBISH_LINK for the council's hard waste page. Return unknown
week labels, missing details and unverified links as null. Withhold
unreadable zones and flag partial results. Either GeoJSON id or OBJECTID
can identify a skipped zone. Both must agree to report its schedule.
If neither is usable, list the IDs left over from the independent index.
A count mismatch or duplicate, conflicting or unexpected numeric ID
invalidates the download.
Exit 2 for invalid input or no match on a populated map, 4 blocked,
5 network failure, 6 unverifiable data. Fixtures trim council attributes
and substitute simple adjacent rectangles.

Mitcham’s robots.txt asks for 20 seconds between council requests and excludes search pages. This lookup uses ArcGIS, which refused robots.txt (403).

On 26 December 2026 the public layer query with where=1=0 returned
empty objectIds and an empty EPSG:4326 FeatureCollection. The fixtures
omit the changing server generation counters. A zero-area map needs
both replies for the full selection.
