# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Regulatory/FeatureServer/10
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `CapitalProgrammeProject`: 2,165 projects on 30 December 2026. 1,276 are
`Closed`, 268 `Concept`, 160 `(Execute) Construction`, 143 `Close`, 132
`(Execute) Investigate`. No start is published for 1,728 and no finish for 1,265.

- There is no edit date in the records or in the layer's metadata, so the answer has
  no `latest_data`.
- 280 projects share a point with another one, so a point may stand for a facility or
  an office and not for the site.
- A description of `N/A` is given as null. The phase and activity `N/A` are kept.
- Published dates are New Zealand midnights, shown as New Zealand dates.
- Place, project number and phase are filtered at the source. Words and activity are
  matched here, over every record left.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- The source lists matching IDs first and each record must then arrive.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
