# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/HardSurface/FeatureServer/6
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `WalkingMountainBikeRoute`: 431 records on 30 December 2026, newest edit
30 November 2026: 429 Open, one Partially open and one Closed (both Okuti Track).
95 records name no activity and 31 have no name. Route 277, Bridle Path, has no
line, so a place search cannot find it. Its `source_errors` says so.

- Names, activity and area are matched here, without case or macrons. A place
  filter runs at the source and takes any track that touches the area.
  `distance_m` is to the nearest part of the track, worked out here.
- `closure_mentioned` looks for "closed", "closure" or "impassable" in the warning,
  comment and description of a record whose status is Open.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- The source lists matching IDs first and each record must then arrive.
- `centre_latitude` and `centre_longitude` are the middle of the track's box, not
  the start of the track.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
