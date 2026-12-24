# Source notes

- Primary owner: Transport for NSW
- Primary source: https://govmapbox-static.prod.cds.transport.nsw.gov.au/safer-roads-map/speed_cameras_data.csv
- Data licence: CC BY 4.0, © State of New South Wales (Transport for NSW)
- Declared outbound hosts: govmapbox-static.prod.cds.transport.nsw.gov.au, www.transport.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [public page](https://www.transport.nsw.gov.au/roadsafety/topics-tips/speeding/enforcement-cameras/speed-camera-locations-map) embeds the speed-cameras map. Its
[CSV](https://govmapbox-static.prod.cds.transport.nsw.gov.au/safer-roads-map/speed_cameras_data.csv) and [GeoJSON](https://govmapbox-static.prod.cds.transport.nsw.gov.au/safer-roads-map/speed_cameras_data.geojson) are unpaged.
The CLI reads all three resources. Join by objectPublicID and reject mismatched
or duplicate IDs, missing rows, inconsistent point coordinates and unexpected
geometry. CSV point precision varies slightly. The geometry file supplies
the coordinates, including LineString and MultiLineString tunnel paths.

A separate table on the public page can identify sites omitted from the map.
Preserve its comment including any addition date, which applies only to
that entry. The files give no overall update date or cadence. Never use
retrieval as a publication date. Paging complete refers to the source files.
Coverage remains partial even when no separate omissions are listed.

If the CSV, the map file and the public page all list nothing, the lookup succeeds
with no results and a warning that camera operation is unknown.
Exit 2 indicates bad filters or no match among listed cameras, 4 blocked or rate limited, 5 a network
failure and 6 changed or inconsistent data. Errors include JSON provenance
in machine mode. The fixture trims the public records read 23 December 2026.

Transport for NSW robots.txt excludes /search/, outside the camera map page used here.
