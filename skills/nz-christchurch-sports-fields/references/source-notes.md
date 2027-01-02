# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Recreation/FeatureServer/3
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset pages and licences. The tool links to them and
never requests them. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

| 30 December 2026 | Sport Field, layer 3 | Sport Area, layer 2 |
|---|---|---|
| `kind` | `field` | `court` |
| Records | 1,089, 280 out of service | 554, 73 out of service |
| `record_id` | `SportFieldID` | `SportAreaID` |
| Most common | football 295, touch 191, rugby 134 | tennis 160, cricket 113, basketball 75, netball 58 |
| No park named | 6 | 4 |

- The two layers number their records separately, so give `kind` with `record_id`.
- `meta.latest_data` is the newest edit in either layer. `meta.layers` has each
  layer's own date. 476 of the 554 areas were last edited together in April 2025.
- Season dates are null where the source has none or holds 1900.
- Training days, match days and booking body are left out: the days belong to past
  seasons, and most booking bodies are `Unknown`.
- Both layers must answer. If one fails the tool gives an error, not half a list.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
