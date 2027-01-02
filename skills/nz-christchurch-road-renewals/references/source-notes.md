# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/3
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `RAMMRoadAssetsFWP`: 5,832 sections on 30 December 2026, newest edit 24
December 2026, financial years 2024/25 to 2029/30. 3,945 are carriageway, 1,540
pathway, 261 channel and 86 entire road width. Statuses: 2,437 `Shortlist`, 1,718
`Works Completed`, 1,337 `Ready To Deliver`, 165 `Under Design/ Project`, 80 `Clash
detection`, 61 `Checks Final`, 32 `Deferred`, 2 `Field validation`.

- `road_id` holds the name in capitals, with short forms and often a branch number
  and a description: `ALDWINS RD 1 WEST`. The name must come first to match, so
  Hendersons Road does not match `CASHMERE RD 1 EAST HENDERSONS RD`.
- Of 1,936 labels, all but about 15 begin with a road in the council's address list.
  Exceptions such as `ZZ WKW/...` walkways can be found by place.
- The programme has no "Durham Street South". It numbers the halves. When a name
  ending in a direction is not found, all sections of the road are given and a note
  says so.
- Programme IDs 7942 and 17687 are each in the source four times, word for word. The
  copies are merged and counted in `identical_records_merged`.
- Any record whose label holds the main word of the name is read, then matched here.
- `--address` and the check of road names ask the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0).
- The source lists matching IDs first and each record must then arrive.
- A `STALE` warning means no edit for 120 days. No refresh interval is published.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
