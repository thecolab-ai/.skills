# Source notes

- Primary owner: Toitū Te Whenua LINZ and Stats NZ
- Primary source: https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/
- Data licence: CC BY 4.0
- Declared outbound hosts: services.arcgis.com,services2.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

All layers are public ArcGIS feature services and need no key. Checked live on 22 December 2026.
The item pages state CC BY 4.0 for every one ("You may use this work for commercial purposes. You
must attribute the creator in your own works." on the LINZ items). The hosts serve no robots.txt.

| Layer | Used for | Boundary year | Data edited |
|---|---|---|---|
| LINZ `LINZ_NZ_Addresses` | `address` | n/a | 8 Dec 2026 |
| LINZ `LINZ_NZ_Place_Names` (NZ Gazetteer) | `place` | n/a | 19 Oct 2026 |
| Stats NZ `Meshblock_Higher_Geographies_2026` | meshblock, SA1, SA2, council, ward, Māori ward, community or local board | 2026 (regional council is 2025) | 31 Mar 2026 |
| Stats NZ `Statistical_Area_1_2023`, `Statistical_Area_2_2023` | SA1 and SA2 | 2023 | 18 Nov 2025 |
| Stats NZ `General_Electorates_2025`, `Māori_Electorates_2025` | electorates | 2025 | 18 Nov 2025 |

LINZ service root: `https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/`.
Stats NZ service root: `https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/`.
`meta.latest_data` is the address or Gazetteer layer's own edit time in UTC, read on each run.

## Address matching

- The query asks for the street number and the first word of the road, then matches locally.
- "St", "Saint", "Street", "Mt", "Mount", "Rd", "SH1" and similar spellings are treated as equal. Macrons are optional.
- Words after the road must be that address's own suburb, town or council. If they aren't, the row goes in `similar`, not in `results`.
- `match: "exact"` means number, unit and letter all agree. If the plain number has no address of its own, its units,
  letters or a range such as 106-110 are listed instead.
- `address_lifecycle` is `Current` or `Proposed`.
- A postcode is ignored: the layer has none.

## Traps

- Every boundary field name carries its year. The 2026 file's regional council field is `REGC2025_V1_00`.
- "Area Outside Ward", "Area Outside Region" and similar are real source values, not missing data.
- `land_or_water` can be `Oceanic` or `Inlet` for a point just off the coast.
- The Gazetteer's `crd_latitude` and `crd_longitude` are cut to whole degrees on some rows, so the CLI uses the geometry.
- Some Gazetteer names have no location. They are listed with `lat: null` (example: Trilobite Promenade).
- Gazetteer status matters: "Unofficial Replaced" is a former name.
- Gazetteer `info_*` fields can name people, so they are never requested.

## JSON and errors

`results` holds matches (or one record for `point`). `match_status` is `one_match`, `several_matches` or `no_match`.
`areas_status` is `complete`, `partial`, `outside_all_areas` or `unavailable`; each boundary set also has its own
`status`, source URL, licence and retrieval time. Errors use the repository envelope with exit codes 2, 4, 5 and 6.
A query that matches over 2,000 records is an error, never a cut-off list.
