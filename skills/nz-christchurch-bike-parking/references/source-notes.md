# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Cycle/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `CycleEquipment`: 2,445 records on 30 December 2026, newest edit 4 December
2026. 2,247 `Cycle Stand`, 96 `Cycle Barrier`, 82 `Unknown`, 17 `Not In List` and 3
`Cycle Repair Station`. 2,389 are `In Service`, 54 `Out of Service` and 2 `Removed`.

- Null in the source: site name 1,652, number of bikes 232, design 873, survey date 91.
- `number_of_stands` is -1 in record 312609. It is given as null and listed in
  `source_errors`.
- The register code at the start of a site name (`PRK_0623 - `) is taken off. Long
  names are cut short in the source.
- Staff comments and photo links are not requested. The comments are mostly loading
  codes.
- Every record is read each time and filtered here. A place filter runs at the source.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- The source lists matching IDs first and each record must then arrive.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
