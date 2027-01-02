# Source notes

- Primary owner: Christchurch City Council and Queenstown Lakes District Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Furniture/FeatureServer/3
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, services1.arcgis.com, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset pages and licences. The tool links to them and
never requests them. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

| 30 December 2026 | Barbecues | Picnic tables | Newest date |
|---|---|---|---|
| Christchurch | 40, all in service | 1,038, 3 not in service | barbecue survey 14 April 2026, table edit 22 December 2026 |
| Queenstown Lakes | 28, all in use | 182 | barbecue edit 30 December 2026 |

Christchurch:

- Fuel: gas 17, electric 15, open fire 6, one `Unknown`, one `Not Applicable`.
- Barbecues have a survey date and no edit date, so `latest_data` is the newest
  survey. Seven have no number of cooking plates, and three say 0.
- The register code before a park name (`PRK_0701 - `) is taken off for reading. The
  full name joins tables to barbecues. Nine tables name no park.

Queenstown Lakes:

- Values are codes. The tool holds the meanings that the layer publishes. A code it
  does not know is null and listed in `source_errors`.
- Barbecues are layer 13. Tables are layer 3 with `SUBTYPE = 1`, because that layer
  also holds seats. In it `FURNTYPE` means the kind of table, not that it is a table.
- The council says that site names are for its own maintenance and that positions
  vary in accuracy.
- Staff notes are not requested, because some hold contact details.

`--address` asks Christchurch's Street Address layer
(`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
