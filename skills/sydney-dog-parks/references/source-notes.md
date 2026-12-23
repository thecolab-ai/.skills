# Source notes

- Primary owner: City of Sydney
- Primary source: https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/Dog_off_leash_parks/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services1.arcgis.com (API), cityofsydney.maps.arcgis.com and creativecommons.org (links only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The council map uses web map 02ab049526534f7ab52f78a733798ec9.
Query its park point layer, excluding the separate indicative polygons.
Use editingInfo.dataLastEditDate in UTC. No refresh cadence is promised.
Compare the complete feature response with a separate count query.
A mismatched count, transfer limit or invalid projection exits 6. Withhold
unreadable records and duplicate IDs and list skipped positions. No match or
invalid input exits 2, access refusals 4 and network failures 5.

The fixture trims the City of Sydney Dog off-leash parks query to three
records. Attribution and licence link are in SKILL.md. The ArcGIS host
returned 403 for robots.txt during verification. The dataset and its
public API were accessible without authentication.
