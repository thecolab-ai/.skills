# Source notes

- Primary owner: NSW Rural Fire Service
- Primary source: https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/Planning_Portal_Hazard/MapServer/229
- Data licence: Creative Commons Attribution (version unspecified)
- Declared outbound hosts: mapprod3.environment.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

NSW Planning Portal Hazard MapServer layer 229 publishes the combined
council mapping. The [NSW catalogue](https://data.nsw.gov.au/data/dataset/nsw-bush-fire-prone-land)
lists Creative Commons Attribution. Individual council maps have separate
metadata. The fixture is a filtered polygon from the layer, credited above.
Update timing varies. LastUpdate is interpreted as Unix milliseconds in UTC.
Empty or unknown guideline labels leave the mapping guideline unknown.

Check the layer identity before each spatial query. Compare the complete
ID list to the returned records. Reject transfer limits, changed counts,
duplicates, unexpected IDs and conflicting GeoJSON identifiers.
Report any indexed IDs left unverified by
bad attributes, geometry or dates. Fail if none can be verified. Legend
colours come from the layer renderer for matching category codes and labels.
Omit a colour if matching legend entries disagree.
An empty ID response can be null. Treat this as unknown coverage. Blocked requests and unavailable
services return errors without repeating the supplied coordinates.

The `empty.json` fixture comes from a point query at 151.21, -33.87 on 2026-12-26.
The service returned `objectIdFieldName` set to `OBJECTID` and `objectIds` set to
null. This exits 0 with no mapped intersections and unknown coverage.
