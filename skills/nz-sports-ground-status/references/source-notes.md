# Source notes

- Primary owner: Selwyn District Council
- Primary source: https://www.selwyn.govt.nz/recreation-And-facilities/sports-ground-closures
- Marlborough District Council: https://www.marlborough.govt.nz/recreation/parks-and-open-spaces/sports-parks/sports-park-status-openclosed
- Whangārei District Council: https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Is-The-Game-On
- Field layer: https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/Is_the_Game_On_view/FeatureServer/0
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
- Data licence: Council copyright with conditions in [reuse notes](../SKILL.md).

One public table each in Selwyn and Marlborough. Neither the Selwyn
render time nor a Marlborough global alert dates a row. No advertised
Selwyn update cadence found.

Whangārei links to a public ArcGIS map. The council describes weekday
updates from noon Monday to Thursday and weekend updates by 3 pm Friday.
The winter layer can retain older records. Request IDs then compare them
to the data query without geometry, creator or editor details. Decode
Field_Status from its returned domain. Use the inspection date alias on
EditDate, converting epoch milliseconds to Pacific/Auckland. A transfer
limit or lost schema fails the lookup. Missing IDs make coverage partial.
Fixtures use trimmed markup and sample records.

Marlborough robots.txt asks for seven seconds between requests, Selwyn excludes query strings, Whangārei leaves the status page accessible and ArcGIS returned HTTP 403 for robots.txt.

The 26 December 2026 ArcGIS queries with `where=1=0` returned empty ID and
feature lists, with unique ID metadata but no field definitions. Both replies
must agree for an empty result. The older fixture with field definitions
also requires a valid status domain and inspection column. An intact HTML table with the expected guidance, headers and empty body reports no listed grounds.

If one name is damaged or missing, keep matches on the readable name,
flag partial coverage and list the affected IDs in the conditions. A miss
is inconclusive in this case. Explicit nulls occur in the published data.
