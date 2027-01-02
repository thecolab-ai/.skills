# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/WaterSupply/FeatureServer/3
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `WaterShutOff`: 498 records on 30 December 2026, back to July 2023. 344 were
`Cancelled` and 104 more `Withdrawn`. Of the 50 left, 43 had a published finish that
had passed. `ActualFinishTime` was null in every record.

- IDs run far past the number of records, so most ended jobs are taken off. There is
  no published rule for when, so this is not a history of outages.
- Every record is read each time and filtered here, so an unlabelled status cannot
  disappear in a query. Statuses are required: a record without one is skipped,
  counted and named.
- `timing`: `past` when the published finish is before now, or a finish is recorded.
  `later` when the start is still to come. `now` in between. `unknown` without times.
- An approved job that was withdrawn after it started is hidden with the cancelled
  ones. The source does not say what a withdrawal means for the water.
- Suburb names come from the jobs and from the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0), which also answers `--address`.
- The source lists matching IDs first and each record must then arrive.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
