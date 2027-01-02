# Source notes

- Primary owner: Christchurch City Council and Gisborne District Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/4
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, services7.arcgis.com, www.arcgis.com, www.civildefence.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset pages and licences, and `www.civildefence.govt.nz`
is the emergency link. The tool links to both and never requests them. Christchurch
publishes no robots.txt for its map server (404).

| | Christchurch | Gisborne |
|---|---|---|
| Records, 30 December 2026 | 14 | 222 |
| Newest date | 4 December 2020, newest record edit | 2 September 2026, last edit of the layer |
| Record fields | area, roads, edit date | road name, route type |
| Types | not published | vehicle, foot, alternate |
| `record_id` | `TsunamiEvacuationRouteID` | `FID`, which can change |

- Gisborne's layer is on Esri's hosted service. Esri's site terms restrict systematic
  harvesting, so the tool asks one question at a time and keeps no copy.
- Gisborne's date comes from `editingInfo.dataLastEditDate` in the layer description.
  If that is missing the records are still given, with a note that their age is
  unknown.
- Gisborne spells one road `Buishmere Road`. Names are given as published.
- `--address` asks Christchurch's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- `distance_m` is to the nearest part of the line, in a straight line.
- The source lists matching IDs first and each record must then arrive.
- A `STALE` warning means that nothing has been edited for two years.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
