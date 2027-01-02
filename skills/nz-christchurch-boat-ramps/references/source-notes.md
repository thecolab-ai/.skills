# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Structure/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `BoatRamp`: 59 records on 30 December 2026, all `In Service`. 47 belong to the
council (`CCC`) and 12 are `Private`.

- Null in the source: length 13, width 35, description 8, survey date 1.
- Two riverside ramps give a length of 0. It is given as null and listed in
  `source_errors`.
- The register code at the start of a site name (`FSH_0021 - `) is taken off. `FSH`
  is the foreshore and `PRK` a park.
- Positions are outlines. `centre_latitude` and `centre_longitude` are the middle of
  the ramp, not its entrance.
- `description` and `comment` are staff notes as published, with their spelling.
- There is no edit date, so `latest_data` is the newest survey.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- The source lists matching IDs first and each record must then arrive.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
