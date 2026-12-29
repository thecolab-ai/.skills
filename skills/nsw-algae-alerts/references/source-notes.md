# Source notes

- Primary owner: WaterNSW
- Primary source: https://nula.waternsw.com.au/arcgis/rest/services/External_Maps/AlgalAlerts/FeatureServer/0
- Data licence: © State of New South Wales through WaterNSW
- Declared outbound hosts: nula.waternsw.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

© State of New South Wales through WaterNSW.
[Copyright conditions](https://www.waternsw.com.au/copyright) apply to the
trimmed site fixture, test legend and retrieved data.

[Map configuration](https://nula.waternsw.com.au/portal/sharing/rest/content/items/8a945ada1ba449a686883c61e35ce6b8/data?f=json)
identifies first_date as Date Last Sampled and supplies count and biovolume
units. The layer declares UTC. Convert ArcGIS milliseconds to Sydney time.
The unrelated Timestamp field has no such label and was ahead of retrieval
when checked. It is excluded. latest_data is the newest sample among the
matches. No fixed refresh interval or complete coverage is assumed.

Use three GETs. Verify current_status against the layer renderer, read all
object IDs, then fetch only the required fields without geometry. Compare
IDs, reject truncation and fail if the result exceeds the one-response limit.
Skip malformed samples and ambiguous duplicate codes after checking IDs.
The map popup labels dom_tox as dominant toxic species and useage as usage.
Latitude and longitude are the popup attributes lat and long. On 26 December
2026 UTC the layer had 117 sites against a 2,000 feature cap. Preserve
separate samples even on the same waterbody.

On 26 December 2026, replacing the where clause with 1=0 returned
objectIds null and an empty point feature set. See empty-ids.json and
empty.json. Verify both responses before reporting no sites.
